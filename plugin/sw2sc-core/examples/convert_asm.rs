//! Converts one assembly as the plugin does, links on: `convert_asm ASM.SLDASM OUT.json [--embed]`.
//! Runs on the host, where a panic says what it is instead of trapping in wasm.
use std::path::Path;

use sw2sc_core::convert::{convert_assembly, Linked};
use sw2sc_core::sha::sha256_hex;
use sw2sc_core::swfile::SwFile;

fn main() {
    let mut args = std::env::args().skip(1);
    let p = args.next().expect("an assembly");
    let out = args.next().expect("an output design path");
    let embed = args.any(|a| a == "--embed");
    let path = Path::new(&p);
    let dir = path.parent().unwrap().to_path_buf();
    let name = path.file_stem().unwrap().to_string_lossy().to_string();
    let file = path.file_name().unwrap().to_string_lossy().to_string();
    let sw = SwFile::open(path).unwrap();
    let mut load = |n: &str| -> Option<Vec<u8>> { std::fs::read(dir.join(n)).ok() };
    let mut linked = |n: &str, b: &[u8]| -> Option<Linked> { Some((format!("{n}.solidcraft"), sha256_hex(b))) };
    let (d, rep) =
        convert_assembly(&sw, &name, &file, true, &mut load, if embed { None } else { Some(&mut linked) })
            .expect("the assembly converts");
    std::fs::write(&out, serde_json::to_vec(&d).unwrap()).unwrap();
    println!("summary: {}", rep.summary);
    println!("{}", serde_json::to_string_pretty(&rep.details).unwrap());
    for (sev, title, subject, message, code) in &rep.items {
        println!("  {sev} {title} [{code}] {subject}: {message}");
    }
}
