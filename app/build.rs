//! Compile data/lookup.json into the embedded lookup table: normalise every phrasing and
//! precompute the index keys with the same code the app uses (src/lookup_norm.rs), so loading
//! the table at runtime is only line slicing (see `compile` there for the format).
//! `lookup::tests::precompiled_table_matches` checks this output equals the app's own compile.

#[path = "src/lookup_norm.rs"]
mod lookup_norm;

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-changed=src/lookup_norm.rs");
    println!("cargo:rerun-if-changed=data/lookup.json");
    let text = std::fs::read_to_string("data/lookup.json").expect("read data/lookup.json");
    let v: serde_json::Value =
        serde_json::from_str(&text).expect("data/lookup.json is not valid JSON");
    let s = |e: &serde_json::Value, k: &str| e[k].as_str().unwrap_or("").to_string();
    let mut oses: Vec<(String, Vec<lookup_norm::EntrySpec>)> = Vec::new();
    for (os, entries) in v["os"]
        .as_object()
        .expect("data/lookup.json: missing \"os\"")
    {
        let specs = entries
            .as_array()
            .into_iter()
            .flatten()
            .map(|e| {
                let mut slots: Vec<(String, String)> = e["slots"]
                    .as_object()
                    .map(|m| {
                        m.iter()
                            .map(|(k, v)| (k.clone(), v.as_str().unwrap_or("").to_string()))
                            .collect()
                    })
                    .unwrap_or_default();
                slots.sort();
                lookup_norm::EntrySpec {
                    id: s(e, "id"),
                    command: s(e, "command"),
                    safety: s(e, "safety"),
                    explanation: s(e, "explanation"),
                    slots,
                    phrasings: e["phrasings"]
                        .as_array()
                        .into_iter()
                        .flatten()
                        .filter_map(|p| p.as_str().map(String::from))
                        .collect(),
                }
            })
            .collect();
        oses.push((os.clone(), specs));
    }
    oses.sort_by(|a, b| a.0.cmp(&b.0));
    let dest = std::path::Path::new(&std::env::var("OUT_DIR").unwrap()).join("lookup.pre");
    std::fs::write(dest, lookup_norm::compile(&oses)).expect("write lookup.pre");
}
