use std::os::raw::{c_char, c_int};

fn lower_byte(byte: u8) -> u8 {
    if byte.is_ascii_uppercase() {
        byte + 32
    } else {
        byte
    }
}

fn count_ci(haystack: &[u8], needle: &[u8]) -> u32 {
    if needle.is_empty() || haystack.len() < needle.len() {
        return 0;
    }
    let first = lower_byte(needle[0]);
    let mut count = 0u32;
    let mut pos = 0usize;
    while pos + needle.len() <= haystack.len() {
        let matched = lower_byte(haystack[pos]) == first
            && haystack[pos..pos + needle.len()]
                .iter()
                .zip(needle)
                .all(|(left, right)| lower_byte(*left) == lower_byte(*right));
        if matched {
            count = count.saturating_add(1);
            pos += needle.len();
        } else {
            pos += 1;
        }
    }
    count
}

pub fn payload_score(text: &[u8]) -> i32 {
    let mut score = 0i32;
    if count_ci(text, b"fromcharcode(") >= 2 {
        score += 4;
    }
    if count_ci(text, b"eval(") >= 1 {
        score += 3;
    }
    if count_ci(text, b"function(") >= 2 {
        score += 2;
    }
    if count_ci(text, b"_0x") >= 20 {
        score += 4;
    }
    if count_ci(text, b"child_process") >= 1 {
        score += 4;
    }
    if count_ci(text, b"slowloris") >= 1 {
        score += 5;
    }
    if count_ci(text, b"cluster") >= 1 {
        score += 2;
    }
    if count_ci(text, b"new net.socket") >= 1 || count_ci(text, b"socket(") >= 2 {
        score += 2;
    }
    if count_ci(text, b"setinterval(") >= 2 {
        score += 2;
    }
    if count_ci(text, b"while(!![])") >= 1 || count_ci(text, b"while (!![])") >= 1 {
        score += 2;
    }
    score
}

#[no_mangle]
pub extern "C" fn rm_payload_score(text: *const c_char, len: usize) -> c_int {
    if text.is_null() {
        return 0;
    }
    let bytes = unsafe { std::slice::from_raw_parts(text as *const u8, len) };
    payload_score(bytes) as c_int
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scores_obfuscated_payload_markers_case_insensitively() {
        assert_eq!(payload_score(b""), 0);
        assert_eq!(payload_score(b"EVAL(x)"), 3);
        assert_eq!(payload_score(b"fromCharCode(1);FROMCHARCODE(2)"), 4);
        assert_eq!(payload_score(b"_0x".repeat(19).as_slice()), 0);
        assert_eq!(payload_score(b"_0x".repeat(20).as_slice()), 4);
        assert_eq!(payload_score(b"child_process slowloris cluster"), 4 + 5 + 2);
    }

    #[test]
    fn socket_and_loop_markers_use_thresholds() {
        assert_eq!(payload_score(b"new net.Socket()"), 2);
        assert_eq!(payload_score(b"socket(a); SOCKET(b)"), 2);
        assert_eq!(payload_score(b"setInterval(f); setinterval(g)"), 2);
        assert_eq!(payload_score(b"while(!![]){ }"), 2);
        assert_eq!(payload_score(b"while (!![]){}"), 2);
    }
}
