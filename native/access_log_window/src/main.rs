use regex::Regex;
use serde_json::Value;
use std::collections::{BTreeMap, HashSet};
use std::env;
use std::fs::{self, File};
use std::io::{self, BufWriter, Read, Seek, SeekFrom, Write};
use std::net::IpAddr;
use std::os::unix::fs::MetadataExt;
use std::process;

const WARMUP_BYTES: i64 = 4 * 1024 * 1024;
const MAX_READ_BYTES: i64 = 32 * 1024 * 1024;
const LIMITER_STATUSES: [i64; 3] = [429, 461, 463];
const DEFAULT_OVERLOAD_IGNORE: &str =
    r"^/locales/|^/assets/|^/favicon\.ico$|^/robots\.txt$|^/favicons/|^/storage/";
const LINE_PATTERN: &str =
    r#"^(\S+)\s+\S+\s+\S+\s+\[([^\]]+)\]\s+"([^"]*)"\s+(\d{3})(?:\s|$)"#;

type Buckets = BTreeMap<i64, BTreeMap<String, [i64; 3]>>;

struct Args {
    log: String,
    state: String,
    out_dir: String,
    window: i64,
    bucket_sec: i64,
    max_ips: i64,
    top: i64,
    accepted_ignore: String,
    overload_ignore: String,
    limiter_ignore: String,
}

fn print_usage() {
    println!(
        "usage: access_log_window --log LOG --state STATE --out-dir DIR \
         [--window 60] [--bucket-sec 5] [--max-ips 8000] [--top 500] \
         [--accepted-ignore-regex RE] [--overload-ignore-regex RE] [--limiter-ignore-regex RE]"
    );
}

fn parse_args() -> Result<Args, String> {
    let mut parser = env::args().skip(1);
    let mut log = None;
    let mut state = None;
    let mut out_dir = None;
    let mut window = 60i64;
    let mut bucket_sec = 5i64;
    let mut max_ips = 8000i64;
    let mut top = 500i64;
    let mut accepted_ignore = String::new();
    let mut overload_ignore = DEFAULT_OVERLOAD_IGNORE.to_string();
    let mut limiter_ignore = String::new();

    while let Some(arg) = parser.next() {
        if arg == "-h" || arg == "--help" {
            print_usage();
            process::exit(0);
        }
        let (name, inline) = match arg.split_once('=') {
            Some((name, value)) => (name.to_string(), Some(value.to_string())),
            None => (arg, None),
        };
        let value = |parser: &mut std::iter::Skip<env::Args>, inline: Option<String>| -> Result<String, String> {
            match inline {
                Some(value) => Ok(value),
                None => parser
                    .next()
                    .ok_or_else(|| format!("argument {}: expected one argument", name)),
            }
        };
        match name.as_str() {
            "--log" => log = Some(value(&mut parser, inline)?),
            "--state" => state = Some(value(&mut parser, inline)?),
            "--out-dir" => out_dir = Some(value(&mut parser, inline)?),
            "--window" => {
                window = value(&mut parser, inline)?
                    .parse()
                    .map_err(|_| "argument --window: invalid int value".to_string())?
            }
            "--bucket-sec" => {
                bucket_sec = value(&mut parser, inline)?
                    .parse()
                    .map_err(|_| "argument --bucket-sec: invalid int value".to_string())?
            }
            "--max-ips" => {
                max_ips = value(&mut parser, inline)?
                    .parse()
                    .map_err(|_| "argument --max-ips: invalid int value".to_string())?
            }
            "--top" => {
                top = value(&mut parser, inline)?
                    .parse()
                    .map_err(|_| "argument --top: invalid int value".to_string())?
            }
            "--accepted-ignore-regex" => accepted_ignore = value(&mut parser, inline)?,
            "--overload-ignore-regex" => overload_ignore = value(&mut parser, inline)?,
            "--limiter-ignore-regex" => limiter_ignore = value(&mut parser, inline)?,
            _ => return Err(format!("unrecognized arguments: {}", name)),
        }
    }

    Ok(Args {
        log: log.ok_or_else(|| "the following arguments are required: --log".to_string())?,
        state: state.ok_or_else(|| "the following arguments are required: --state".to_string())?,
        out_dir: out_dir
            .ok_or_else(|| "the following arguments are required: --out-dir".to_string())?,
        window,
        bucket_sec,
        max_ips,
        top,
        accepted_ignore,
        overload_ignore,
        limiter_ignore,
    })
}

fn compile_regex(pattern: &str) -> Option<Regex> {
    if pattern.is_empty() {
        return None;
    }
    Regex::new(pattern).ok()
}

fn regex_matches(regex: &Option<Regex>, value: &str) -> bool {
    match regex {
        Some(regex) => regex.is_match(value),
        None => false,
    }
}

fn parse_ip(raw: &str) -> Option<String> {
    let raw = raw.trim();
    let value: &str = if raw.starts_with('[') {
        let rest = &raw[1..];
        let end = rest.find(']')?;
        let inside = &rest[..end];
        if inside.is_empty() {
            return None;
        }
        let suffix = &rest[end + 1..];
        if !suffix.is_empty() {
            let port = suffix.strip_prefix(':')?;
            if port.is_empty() || !port.bytes().all(|b| b.is_ascii_digit()) {
                return None;
            }
        }
        inside
    } else if raw.bytes().filter(|b| *b == b':').count() == 1 {
        let (host, port) = raw.rsplit_once(':')?;
        if !port.is_empty() && port.bytes().all(|b| b.is_ascii_digit()) {
            host
        } else {
            raw
        }
    } else {
        raw
    };

    let addr: IpAddr = value.parse().ok()?;
    match addr {
        IpAddr::V4(addr) => {
            let octets = addr.octets();
            if addr.is_loopback() || addr.is_unspecified() || (octets[0] & 0xf0) == 0xe0 {
                return None;
            }
        }
        IpAddr::V6(addr) => {
            let octets = addr.octets();
            if addr.is_loopback() || addr.is_unspecified() || octets[0] == 0xff {
                return None;
            }
        }
    }
    Some(addr.to_string())
}

fn split_lines_python(text: &str) -> Vec<&str> {
    let mut lines = Vec::new();
    let mut start = 0usize;
    let mut chars = text.char_indices().peekable();
    while let Some((index, ch)) = chars.next() {
        let separator = matches!(
            ch,
            '\n' | '\r' | '\x0b' | '\x0c' | '\x1c' | '\x1d' | '\x1e' | '\u{85}' | '\u{2028}' | '\u{2029}'
        );
        if !separator {
            continue;
        }
        lines.push(&text[start..index]);
        if ch == '\r' {
            if let Some(&(next_index, next_char)) = chars.peek() {
                if next_char == '\n' {
                    chars.next();
                    start = next_index + 1;
                    continue;
                }
            }
        }
        start = index + ch.len_utf8();
    }
    if start < text.len() {
        lines.push(&text[start..]);
    }
    lines
}

fn normalize_path(target: &str) -> String {
    let mut target = target;
    if target.is_empty() || target == "-" || target == "*" {
        return "/".to_string();
    }
    if target.starts_with("http://") || target.starts_with("https://") {
        let rest = target.split_once("://").map(|(_, value)| value).unwrap_or("");
        target = match rest.find('/') {
            Some(index) => &rest[index..],
            None => "/",
        };
    }
    let path = target.split_once('?').map(|(value, _)| value).unwrap_or(target);
    let path = if path.is_empty() { "/" } else { path };
    let mut out = String::with_capacity(path.len());
    let mut previous_slash = false;
    for ch in path.chars() {
        if ch == '/' {
            if !previous_slash {
                out.push('/');
            }
            previous_slash = true;
        } else {
            out.push(ch);
            previous_slash = false;
        }
    }
    out
}

fn month_number(month: &str) -> Option<u32> {
    let bytes = month.as_bytes();
    if bytes.len() != 3 {
        return None;
    }
    let b0 = bytes[0].to_ascii_lowercase();
    let b1 = bytes[1].to_ascii_lowercase();
    let b2 = bytes[2].to_ascii_lowercase();
    match (b0, b1, b2) {
        (b'j', b'a', b'n') => Some(1),
        (b'f', b'e', b'b') => Some(2),
        (b'm', b'a', b'r') => Some(3),
        (b'a', b'p', b'r') => Some(4),
        (b'm', b'a', b'y') => Some(5),
        (b'j', b'u', b'n') => Some(6),
        (b'j', b'u', b'l') => Some(7),
        (b'a', b'u', b'g') => Some(8),
        (b's', b'e', b'p') => Some(9),
        (b'o', b'c', b't') => Some(10),
        (b'n', b'o', b'v') => Some(11),
        (b'd', b'e', b'c') => Some(12),
        _ => None,
    }
}

fn parse_decimal(bytes: &[u8]) -> Option<u32> {
    if bytes.is_empty() {
        return None;
    }
    let mut value: u32 = 0;
    for byte in bytes {
        if !byte.is_ascii_digit() {
            return None;
        }
        value = value.checked_mul(10)?.checked_add((byte - b'0') as u32)?;
    }
    Some(value)
}

fn days_in_month(year: i64, month: u32) -> u32 {
    match month {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => {
            if (year % 4 == 0 && year % 100 != 0) || year % 400 == 0 {
                29
            } else {
                28
            }
        }
        _ => 0,
    }
}

fn days_from_civil(year: i64, month: u32, day: u32) -> i64 {
    let year = year - if month <= 2 { 1 } else { 0 };
    let era = if year >= 0 { year } else { year - 399 } / 400;
    let year_of_era = year - era * 400;
    let month_prime = (month as i64 + 9) % 12;
    let day_of_year = (153 * month_prime + 2) / 5 + day as i64 - 1;
    let day_of_era =
        year_of_era * 365 + year_of_era / 4 - year_of_era / 100 + day_of_year;
    era * 146097 + day_of_era - 719468
}

fn parse_timezone(zone: &str) -> Option<i64> {
    if zone == "Z" {
        return Some(0);
    }
    let sign = match zone.as_bytes().first()? {
        b'+' => 1,
        b'-' => -1,
        _ => return None,
    };
    let rest = &zone[1..];
    let (hour_part, minute_part) = if rest.len() == 4 {
        (&rest[..2], &rest[2..])
    } else if rest.len() == 5 && rest.as_bytes()[2] == b':' {
        (&rest[..2], &rest[3..])
    } else {
        return None;
    };
    let hour = parse_decimal(hour_part.as_bytes())?;
    let minute = parse_decimal(minute_part.as_bytes())?;
    if hour > 23 || minute > 59 {
        return None;
    }
    Some(sign * (hour as i64 * 3600 + minute as i64 * 60))
}

fn parse_timestamp(value: &str) -> Option<i64> {
    let (date, rest) = value.split_once(':')?;
    let split_index = rest.find(char::is_whitespace)?;
    let time = &rest[..split_index];
    let zone = rest[split_index..].trim();
    if zone.is_empty() || zone.contains(char::is_whitespace) {
        return None;
    }

    let mut date_parts = date.split('/');
    let day_part = date_parts.next()?.trim();
    let month_part = date_parts.next()?;
    let year_part = date_parts.next()?;
    if date_parts.next().is_some() || day_part.is_empty() || day_part.len() > 2 {
        return None;
    }
    let day = parse_decimal(day_part.as_bytes())?;
    let month = month_number(month_part)?;
    if year_part.len() != 4 {
        return None;
    }
    let year = parse_decimal(year_part.as_bytes())? as i64;
    if year == 0 {
        return None;
    }
    if day == 0 || day > days_in_month(year, month) {
        return None;
    }

    let mut time_parts = time.split(':');
    let hour_part = time_parts.next()?;
    let minute_part = time_parts.next()?;
    let second_part = time_parts.next()?;
    if time_parts.next().is_some()
        || hour_part.len() != 2
        || minute_part.len() != 2
        || second_part.len() != 2
    {
        return None;
    }
    let hour = parse_decimal(hour_part.as_bytes())?;
    let minute = parse_decimal(minute_part.as_bytes())?;
    let second = parse_decimal(second_part.as_bytes())?;
    if hour > 23 || minute > 59 || second > 59 {
        return None;
    }

    let offset = parse_timezone(zone)?;
    let days = days_from_civil(year, month, day);
    Some(days * 86400 + hour as i64 * 3600 + minute as i64 * 60 + second as i64 - offset)
}

fn parse_line(
    line: &str,
    line_regex: &Regex,
    now: f64,
    window_sec: i64,
    bucket_sec: i64,
) -> Option<(String, i64, String, i64)> {
    let captures = line_regex.captures(line)?;
    let ip = parse_ip(captures.get(1)?.as_str())?;
    let mut ts = parse_timestamp(captures.get(2)?.as_str())? as f64;
    if ts > now + 300.0 {
        ts = now;
    }
    if ts < now - window_sec as f64 - bucket_sec as f64 * 2.0 {
        return None;
    }
    let request = captures.get(3)?.as_str();
    let mut parts = request.split_whitespace();
    parts.next()?;
    let path = normalize_path(parts.next()?);
    let status: i64 = captures.get(4)?.as_str().parse().ok()?;
    let bucket = ((ts / bucket_sec as f64).floor() as i64) * bucket_sec;
    Some((ip, bucket, path, status))
}

fn json_i64(value: &Value) -> i64 {
    match value {
        Value::Number(number) => {
            if let Some(integer) = number.as_i64() {
                integer
            } else if let Some(unsigned) = number.as_u64() {
                unsigned.min(i64::MAX as u64) as i64
            } else if let Some(float) = number.as_f64() {
                float.trunc() as i64
            } else {
                0
            }
        }
        Value::String(text) => text.trim().parse::<i64>().unwrap_or(0),
        Value::Bool(flag) => {
            if *flag {
                1
            } else {
                0
            }
        }
        _ => 0,
    }
}

fn load_state(path: &str) -> (i64, i64, Buckets) {
    let text = match fs::read_to_string(path) {
        Ok(text) => text,
        Err(_) => return (0, 0, BTreeMap::new()),
    };
    let root: Value = match serde_json::from_str(&text) {
        Ok(value) => value,
        Err(_) => return (0, 0, BTreeMap::new()),
    };
    let object = match root.as_object() {
        Some(object) => object,
        None => return (0, 0, BTreeMap::new()),
    };
    let inode = object.get("inode").map(json_i64).unwrap_or(0);
    let offset = object.get("offset").map(json_i64).unwrap_or(0);
    let mut buckets: Buckets = BTreeMap::new();
    if let Some(Value::Object(bucket_object)) = object.get("buckets") {
        for (bucket_key, bucket_value) in bucket_object {
            let bucket = match bucket_key.parse::<i64>() {
                Ok(bucket) => bucket,
                Err(_) => continue,
            };
            let bucket_map_value = match bucket_value.as_object() {
                Some(map) => map,
                None => continue,
            };
            let mut bucket_map: BTreeMap<String, [i64; 3]> = BTreeMap::new();
            for (ip, entry_value) in bucket_map_value {
                let array = match entry_value.as_array() {
                    Some(array) if array.len() == 3 => array,
                    _ => continue,
                };
                let entry = [
                    json_i64(&array[0]),
                    json_i64(&array[1]),
                    json_i64(&array[2]),
                ];
                bucket_map.insert(ip.clone(), entry);
            }
            buckets.insert(bucket, bucket_map);
        }
    }
    (inode, offset, buckets)
}

struct ReadResult {
    bytes: Vec<u8>,
    inode: i64,
    offset: i64,
    reset: bool,
}

fn skip_line(file: &mut File) -> io::Result<()> {
    let mut byte = [0u8; 1];
    loop {
        let read = file.read(&mut byte)?;
        if read == 0 || byte[0] == b'\n' {
            return Ok(());
        }
    }
}

fn read_new_bytes(path: &str, state_inode: i64, state_offset: i64) -> ReadResult {
    let metadata = match fs::metadata(path) {
        Ok(metadata) => metadata,
        Err(_) => {
            return ReadResult {
                bytes: Vec::new(),
                inode: state_inode,
                offset: state_offset,
                reset: false,
            }
        }
    };
    let inode = metadata.ino() as i64;
    let size = metadata.len() as i64;
    let mut offset = state_offset;
    let mut reset = false;
    if state_inode != inode || offset > size || offset < 0 {
        offset = (size - WARMUP_BYTES).max(0);
        reset = true;
    }
    if size - offset > MAX_READ_BYTES {
        offset = size - MAX_READ_BYTES;
    }
    if offset == size {
        return ReadResult {
            bytes: Vec::new(),
            inode,
            offset,
            reset,
        };
    }

    let mut file = match File::open(path) {
        Ok(file) => file,
        Err(_) => {
            return ReadResult {
                bytes: Vec::new(),
                inode,
                offset,
                reset,
            }
        }
    };
    let current_offset = offset;
    let result = (|| -> io::Result<(Vec<u8>, i64)> {
        if offset > 0 {
            file.seek(SeekFrom::Start((offset - 1) as u64))?;
            let mut previous = [0u8; 1];
            let read = file.read(&mut previous)?;
            if read == 0 || previous[0] != b'\n' {
                skip_line(&mut file)?;
                offset = file.stream_position()? as i64;
            }
        }
        if size - offset > MAX_READ_BYTES {
            file.seek(SeekFrom::Start((size - MAX_READ_BYTES) as u64))?;
            offset = file.stream_position()? as i64;
            skip_line(&mut file)?;
            offset = file.stream_position()? as i64;
        }
        let mut bytes = Vec::new();
        file.read_to_end(&mut bytes)?;
        let new_offset = file.stream_position()? as i64;
        Ok((bytes, new_offset))
    })();

    match result {
        Ok((bytes, new_offset)) => ReadResult {
            bytes,
            inode,
            offset: new_offset,
            reset,
        },
        Err(_) => ReadResult {
            bytes: Vec::new(),
            inode,
            offset: current_offset,
            reset,
        },
    }
}

fn write_json_string(writer: &mut impl Write, value: &str) -> io::Result<()> {
    if value
        .bytes()
        .all(|b| b.is_ascii_alphanumeric() || b == b'.' || b == b':' || b == b'-' || b == b'_')
    {
        writer.write_all(value.as_bytes())
    } else {
        let escaped = serde_json::to_string(value)
            .map_err(|error| io::Error::new(io::ErrorKind::Other, error))?;
        writer.write_all(escaped.as_bytes())
    }
}

fn save_state(
    path: &str,
    inode: i64,
    offset: i64,
    buckets: &Buckets,
) -> io::Result<()> {
    let temporary = format!("{}.tmp.{}", path, process::id());
    {
        let file = File::create(&temporary)?;
        let mut writer = BufWriter::new(file);
        writer.write_all(b"{\"version\":1,\"inode\":")?;
        write!(writer, "{},\"offset\":{},\"buckets\":{{", inode, offset)?;
        let mut first_bucket = true;
        for (bucket, bucket_map) in buckets {
            if !first_bucket {
                writer.write_all(b",")?;
            }
            first_bucket = false;
            write!(writer, "\"{}\":{{", bucket)?;
            let mut first_ip = true;
            for (ip, counts) in bucket_map {
                if !first_ip {
                    writer.write_all(b",")?;
                }
                first_ip = false;
                writer.write_all(b"\"")?;
                write_json_string(&mut writer, ip)?;
                write!(
                    writer,
                    "\":[{},{},{}]",
                    counts[0], counts[1], counts[2]
                )?;
            }
            writer.write_all(b"}")?;
        }
        writer.write_all(b"}}")?;
        writer.flush()?;
    }
    fs::rename(&temporary, path)
}

fn write_rows(path: &str, rows: &[(i64, String)]) -> io::Result<()> {
    let temporary = format!("{}.tmp.{}", path, process::id());
    {
        let file = File::create(&temporary)?;
        let mut writer = BufWriter::new(file);
        for (count, ip) in rows {
            writeln!(writer, "{:8} {}", count, ip)?;
        }
        writer.flush()?;
    }
    fs::rename(&temporary, path)
}

fn save_summary(
    path: &str,
    args: &Args,
    window_sec: i64,
    bucket_sec: i64,
    generated_at: i64,
    lines_processed: usize,
    accepted_total: i64,
    overload_total: i64,
    limiter_total: i64,
    unique_ips: usize,
    accepted_rows: &[(i64, String)],
    overload_rows: &[(i64, String)],
    limiter_rows: &[(i64, String)],
) -> io::Result<()> {
    let temporary = format!("{}.tmp.{}", path, process::id());
    {
        let file = File::create(&temporary)?;
        let mut writer = BufWriter::new(file);
        write!(
            writer,
            "{{\"version\":1,\"window_sec\":{},\"bucket_sec\":{},\"generated_at\":{},\"lines_processed\":{},\"accepted_total\":{},\"overload_total\":{},\"limiter_total\":{},\"unique_ips\":{},\"top_accepted\":{},\"top_overload\":{},\"top_limiter\":{}}}",
            window_sec,
            bucket_sec,
            generated_at,
            lines_processed,
            accepted_total,
            overload_total,
            limiter_total,
            unique_ips,
            accepted_rows.first().map(|row| row.0).unwrap_or(0),
            overload_rows.first().map(|row| row.0).unwrap_or(0),
            limiter_rows.first().map(|row| row.0).unwrap_or(0),
        )?;
        writer.flush()?;
    }
    let _ = args;
    fs::rename(&temporary, path)
}

fn sort_totals(totals: BTreeMap<String, i64>, top_n: usize) -> Vec<(i64, String)> {
    let mut rows: Vec<(i64, String)> = totals.into_iter().map(|(ip, count)| (count, ip)).collect();
    rows.sort_by(|left, right| {
        right
            .0
            .cmp(&left.0)
            .then_with(|| left.1.cmp(&right.1))
    });
    rows.truncate(top_n);
    rows
}

fn run() -> Result<(), String> {
    let args = parse_args()?;
    let window_sec = args.window.clamp(10, 600);
    let bucket_sec = args.bucket_sec.clamp(1, 60);
    let max_ips = args.max_ips.max(100) as usize;
    let top_n = args.top.max(1) as usize;

    fs::create_dir_all(&args.out_dir).map_err(|error| error.to_string())?;

    let accepted_ignore = compile_regex(&args.accepted_ignore);
    let overload_ignore = compile_regex(&args.overload_ignore);
    let limiter_ignore = compile_regex(&args.limiter_ignore);
    let line_regex = Regex::new(LINE_PATTERN).map_err(|error| error.to_string())?;

    let (state_inode, state_offset, mut buckets) = load_state(&args.state);
    let read = read_new_bytes(&args.log, state_inode, state_offset);
    if read.reset {
        buckets.clear();
    }

    let now = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|duration| duration.as_secs_f64())
        .unwrap_or(0.0);
    let cutoff_bucket =
        ((now - window_sec as f64) / bucket_sec as f64).floor() as i64 * bucket_sec;

    let text = String::from_utf8_lossy(&read.bytes);
    let lines = split_lines_python(&text);
    let lines_processed = lines.len();
    for line in lines {
        if let Some((ip, bucket, path, status)) =
            parse_line(line, &line_regex, now, window_sec, bucket_sec)
        {
            if bucket < cutoff_bucket {
                continue;
            }
            let bucket_map = buckets.entry(bucket).or_default();
            if !bucket_map.contains_key(&ip) && bucket_map.len() >= max_ips {
                continue;
            }
            let entry = bucket_map.entry(ip).or_insert([0, 0, 0]);
            if (200..=399).contains(&status) && !regex_matches(&accepted_ignore, &path) {
                entry[0] += 1;
            }
            if !(200..=399).contains(&status) && !regex_matches(&overload_ignore, &path) {
                entry[1] += 1;
            }
            if LIMITER_STATUSES.contains(&status) && !regex_matches(&limiter_ignore, &path) {
                entry[2] += 1;
            }
        }
    }

    buckets.retain(|bucket, _| *bucket >= cutoff_bucket);

    let mut accepted = BTreeMap::<String, i64>::new();
    let mut overload = BTreeMap::<String, i64>::new();
    let mut limiter = BTreeMap::<String, i64>::new();
    for bucket_map in buckets.values() {
        for (ip, counts) in bucket_map {
            if counts[0] > 0 {
                *accepted.entry(ip.clone()).or_insert(0) += counts[0];
            }
            if counts[1] > 0 {
                *overload.entry(ip.clone()).or_insert(0) += counts[1];
            }
            if counts[2] > 0 {
                *limiter.entry(ip.clone()).or_insert(0) += counts[2];
            }
        }
    }

    let accepted_total: i64 = accepted.values().sum();
    let overload_total: i64 = overload.values().sum();
    let limiter_total: i64 = limiter.values().sum();
    let mut unique_ips = HashSet::new();
    unique_ips.extend(accepted.keys().cloned());
    unique_ips.extend(overload.keys().cloned());

    let accepted_rows = sort_totals(accepted, top_n);
    let overload_rows = sort_totals(overload, top_n);
    let limiter_rows = sort_totals(limiter, top_n);

    write_rows(
        &format!("{}/accepted.txt", args.out_dir),
        &accepted_rows,
    )
    .map_err(|error| error.to_string())?;
    write_rows(
        &format!("{}/overload.txt", args.out_dir),
        &overload_rows,
    )
    .map_err(|error| error.to_string())?;
    write_rows(
        &format!("{}/limiter.txt", args.out_dir),
        &limiter_rows,
    )
    .map_err(|error| error.to_string())?;
    save_summary(
        &format!("{}/summary.json", args.out_dir),
        &args,
        window_sec,
        bucket_sec,
        now as i64,
        lines_processed,
        accepted_total,
        overload_total,
        limiter_total,
        unique_ips.len(),
        &accepted_rows,
        &overload_rows,
        &limiter_rows,
    )
    .map_err(|error| error.to_string())?;
    save_state(&args.state, read.inode, read.offset, &buckets)
        .map_err(|error| error.to_string())?;
    Ok(())
}

fn main() {
    match run() {
        Ok(()) => {}
        Err(message) => {
            eprintln!("access_log_window: {}", message);
            process::exit(2);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_ips_like_python() {
        assert_eq!(parse_ip("1.2.3.4"), Some("1.2.3.4".to_string()));
        assert_eq!(parse_ip("1.2.3.4:443"), Some("1.2.3.4".to_string()));
        assert_eq!(
            parse_ip("[2001:0db8::1]:443"),
            Some("2001:db8::1".to_string())
        );
        assert_eq!(
            parse_ip("2001:0DB8::1"),
            Some("2001:db8::1".to_string())
        );
        assert_eq!(parse_ip("127.0.0.1"), None);
        assert_eq!(parse_ip("::1"), None);
        assert_eq!(parse_ip("224.0.0.1"), None);
        assert_eq!(parse_ip("ff02::1"), None);
        assert_eq!(parse_ip("0.0.0.0"), None);
        assert_eq!(parse_ip("::"), None);
        assert_eq!(parse_ip("bad"), None);
    }

    #[test]
    fn splits_lines_like_python() {
        assert_eq!(split_lines_python(""), Vec::<&str>::new());
        assert_eq!(split_lines_python("a\n"), vec!["a"]);
        assert_eq!(split_lines_python("a\n\n"), vec!["a", ""]);
        assert_eq!(split_lines_python("a\r\nb\rc"), vec!["a", "b", "c"]);
        assert_eq!(split_lines_python("a\x0bb\x0cc\x1cd"), vec!["a", "b", "c", "d"]);
        assert_eq!(split_lines_python("a\u{2028}b\u{2029}c"), vec!["a", "b", "c"]);
        assert_eq!(split_lines_python("\n"), vec![""]);
    }

    #[test]
    fn normalizes_paths_like_python() {
        assert_eq!(normalize_path(""), "/");
        assert_eq!(normalize_path("-"), "/");
        assert_eq!(normalize_path("*"), "/");
        assert_eq!(normalize_path("/a//b?x=1"), "/a/b");
        assert_eq!(normalize_path("https://host"), "/");
        assert_eq!(normalize_path("http://host/a//b"), "/a/b");
        assert_eq!(normalize_path("?x=1"), "/");
    }

    #[test]
    fn parses_timestamps_like_python() {
        assert_eq!(
            parse_timestamp("23/Dec/2026:08:38:22 +0000"),
            Some(1798015102)
        );
        assert_eq!(
            parse_timestamp("01/Jan/1970:01:00:00 +0100"),
            Some(0)
        );
        assert_eq!(
            parse_timestamp("31/Dec/1969:23:59:59 +0000"),
            Some(-1)
        );
        assert_eq!(parse_timestamp("29/Feb/2024:00:00:00 +0000").is_some(), true);
        assert_eq!(parse_timestamp("29/Feb/2023:00:00:00 +0000"), None);
        assert_eq!(parse_timestamp("bad"), None);
    }
}
