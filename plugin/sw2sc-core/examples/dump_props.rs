//! Prints each file's user-defined properties and its `KeyWords` reading as JSON lines, to compare
//! with the Python.
use serde_json::json;
use sw2sc_core::{convert::feature_list, props, swfile::SwFile};

fn main() {
    for p in std::env::args().skip(1) {
        let line = match SwFile::open(std::path::Path::new(&p)) {
            Ok(f) => {
                let mut out = serde_json::json!({"file": p});
                match f.xml(props::CUSTOM_STREAM) {
                    Some(x) => {
                        let read = props::from_custom_xml(&x);
                        out["props"] = json!(read.iter().map(|(k, v)| [k.as_str(), v.as_str()]).collect::<Vec<_>>());
                    }
                    None => out["props"] = serde_json::Value::Null,
                }
                match f.xml(sw2sc_core::convert::KEYWORDS_STREAM) {
                    Some(x) => {
                        let (feats, configs, material) = sw2sc_core::model::parse_keywords(&x);
                        out["configurations"] = json!(configs);
                        out["material"] = json!(material);
                        out["features"] = json!(feature_list(&feats));
                    }
                    None => out["features"] = serde_json::Value::Null,
                }
                out
            }
            Err(e) => serde_json::json!({"file": p, "error": e.0}),
        };
        println!("{line}");
    }
}
