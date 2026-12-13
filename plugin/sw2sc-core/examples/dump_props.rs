//! Prints each file's user-defined properties as JSON lines, to compare with the Python.
use sw2sc_core::{props, swfile::SwFile};

fn main() {
    for p in std::env::args().skip(1) {
        let line = match SwFile::open(std::path::Path::new(&p)) {
            Ok(f) => match f.xml(props::CUSTOM_STREAM) {
                Some(x) => {
                    let read = props::from_custom_xml(&x);
                    let list: Vec<[&str; 2]> = read.iter().map(|(k, v)| [k.as_str(), v.as_str()]).collect();
                    serde_json::json!({"file": p, "props": list})
                }
                None => serde_json::json!({"file": p, "props": null}),
            },
            Err(e) => serde_json::json!({"file": p, "error": e.0}),
        };
        println!("{line}");
    }
}
