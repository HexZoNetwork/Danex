use std::collections::{BTreeMap, HashMap};
use std::ffi::CStr;
use std::os::raw::{c_char, c_int};
use std::sync::{Mutex, OnceLock};
use std::time::{SystemTime, UNIX_EPOCH};

const WINDOW_SEC: u64 = 30;
const MAX_BUCKETS: usize = 100_000;

struct Bucket {
    sec: u64,
    count: u32,
}

#[derive(Default)]
struct State {
    buckets: HashMap<String, Bucket>,
    order: BTreeMap<(u64, String), ()>,
    last_cleanup: u64,
}

fn allow_at(state: &mut State, key: &str, per_sec: i32, now: u64) -> bool {
    if now != state.last_cleanup {
        state.last_cleanup = now;
        while let Some((&(sec, ref old_key), _)) = state.order.iter().next() {
            if sec + WINDOW_SEC >= now {
                break;
            }
            let old_key = old_key.clone();
            state.order.remove(&(sec, old_key.clone()));
            state.buckets.remove(&old_key);
        }
    }

    let count = if let Some(bucket) = state.buckets.get_mut(key) {
        if bucket.sec != now {
            let old_sec = bucket.sec;
            state.order.remove(&(old_sec, key.to_string()));
            bucket.sec = now;
            bucket.count = 1;
            state.order.insert((now, key.to_string()), ());
        } else {
            bucket.count = bucket.count.saturating_add(1);
        }
        bucket.count
    } else {
        state
            .buckets
            .insert(key.to_string(), Bucket { sec: now, count: 1 });
        state.order.insert((now, key.to_string()), ());
        1
    };

    while state.buckets.len() > MAX_BUCKETS {
        let Some((&(sec, ref old_key), _)) = state.order.iter().next() else {
            break;
        };
        let old_key = old_key.clone();
        state.order.remove(&(sec, old_key.clone()));
        state.buckets.remove(&old_key);
    }

    per_sec > 0 && count <= per_sec as u32
}

static STATE: OnceLock<Mutex<State>> = OnceLock::new();

fn state() -> &'static Mutex<State> {
    STATE.get_or_init(|| Mutex::new(State::default()))
}

#[no_mangle]
pub extern "C" fn cg_source_bucket_allow(key: *const c_char, per_sec: c_int) -> u8 {
    if key.is_null() {
        return 0;
    }
    let key = unsafe { CStr::from_ptr(key) }.to_string_lossy();
    let now = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|duration| duration.as_secs())
        .unwrap_or(0);
    let mut state = state().lock().unwrap_or_else(|poisoned| poisoned.into_inner());
    u8::from(allow_at(&mut state, &key, per_sec, now))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn limits_per_second_and_rolls_window() {
        let mut state = State::default();
        assert!(allow_at(&mut state, "k", 2, 100));
        assert!(allow_at(&mut state, "k", 2, 100));
        assert!(!allow_at(&mut state, "k", 2, 100));
        assert!(allow_at(&mut state, "k", 2, 101));
        assert!(allow_at(&mut state, "k", 2, 101));
        assert!(!allow_at(&mut state, "k", 2, 101));
    }

    #[test]
    fn removes_expired_buckets() {
        let mut state = State::default();
        assert!(allow_at(&mut state, "old", 1, 100));
        assert!(allow_at(&mut state, "new", 1, 131));
        assert!(!state.buckets.contains_key("old"));
        assert!(state.buckets.contains_key("new"));
        assert_eq!(state.order.len(), 1);
    }
}
