//! Verified lookup table, matched before the model runs.
//!
//! The table (`data/lookup.json`, built by `scripts/build-lookup.py` from catalog entries
//! with `common=true` and a non-empty `verified`) is embedded in the binary and parsed once.
//! `SHELP_LOOKUP_FILE` replaces it (tests, experiments).
//!
//! Matching, most to least strict (all on normalised text, see [`normalize`]):
//! 1. exact phrase (filler words removed, plurals stemmed, a few synonyms folded);
//! 2. same set of content words (articles, "my", "the", ... ignored);
//! 3. ordered template match with typed slots (`kill the process on port {port}`);
//! 4. fuzzy: IDF-weighted Jaccard over content words with a high threshold, a margin
//!    over the runner-up, and hard vetoes (polarity words such as older/newer or
//!    list/delete must agree, no unknown extra words, no unused numbers or paths).
//!
//! Requests with a negation ("don't", "without", "except", ...) only take an exact match.
//! A slot template is applied only when every slot gets a valid value; values are
//! restricted to a shell-safe character set and never start with `-`.

use crate::lookup_norm::*;
use serde::Deserialize;
use std::borrow::Cow;
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

/// data/lookup.json, compiled by build.rs (format: lookup_norm.rs `compile`).
static PRE: &str = include_str!(concat!(env!("OUT_DIR"), "/lookup.pre"));

/// Fuzzy acceptance threshold (weighted Jaccard).
const FUZZY_MIN: f32 = 0.80;
/// Best entry must beat the best entry with a different command by this much.
const FUZZY_MARGIN: f32 = 0.10;
/// Longer requests (in content words) skip fuzzy matching.
const FUZZY_MAX_WORDS: usize = 10;

#[derive(Debug, Clone, PartialEq)]
pub struct Hit {
    pub id: String,
    pub command: String,
    pub safety: String,
    pub explanation: String,
    /// 1.0 exact, 0.97 same words, 0.95 template, else the fuzzy similarity.
    pub score: f32,
    pub how: &'static str,
}

// ---------------------------------------------------------------- file format

#[derive(Deserialize)]
struct FileTable {
    #[allow(dead_code)]
    #[serde(default)]
    version: u32,
    os: HashMap<String, Vec<FileEntry>>,
}

#[derive(Deserialize)]
struct FileEntry {
    id: String,
    command: String,
    safety: String,
    explanation: String,
    /// slot name -> kind: "num" | "arg[:ext,ext]" | "word" | "any"
    #[serde(default)]
    slots: HashMap<String, String>,
    phrasings: Vec<String>,
}

/// lookup.json text -> the compiled line format (same function build.rs uses).
fn compile_json(json: &str) -> anyhow::Result<String> {
    let f: FileTable = serde_json::from_str(json)?;
    let mut oses: Vec<(String, Vec<EntrySpec>)> =
        f.os.into_iter()
            .map(|(os, entries)| {
                let specs = entries
                    .into_iter()
                    .map(|e| {
                        let mut slots: Vec<(String, String)> = e.slots.into_iter().collect();
                        slots.sort();
                        EntrySpec {
                            id: e.id,
                            command: e.command,
                            safety: e.safety,
                            explanation: e.explanation,
                            slots,
                            phrasings: e.phrasings,
                        }
                    })
                    .collect();
                (os, specs)
            })
            .collect();
    oses.sort_by(|a, b| a.0.cmp(&b.0));
    Ok(compile(&oses))
}

/// Normalised words of a request, for tests and debugging.
#[cfg(test)]
fn normalize(s: &str) -> Vec<String> {
    normalize_with(s, None)
        .unwrap()
        .toks
        .into_iter()
        .map(|t| t.norm.into_owned())
        .collect()
}

// ---------------------------------------------------------------- table

/// An entry (E line), parsed when a phrasing of it is tried.
struct Entry {
    id: Cow<'static, str>,
    command: Cow<'static, str>,
    safety: Cow<'static, str>,
    explanation: Cow<'static, str>,
    slot_names: Vec<String>,
    /// Arg slots restricted to file extensions ("tgz" -> ["tar.gz", "tgz"], "py" -> ["py"]).
    exts: HashMap<String, Vec<String>>,
}

/// A phrasing (P line), parsed when it is tried.
struct Phr {
    entry: usize,
    has_slots: bool,
    /// Soft words that were dropped, space separated.
    soft: Cow<'static, str>,
    norm: Norm,
}

/// One OS of the compiled table: the body text plus section bounds. Nothing is indexed at
/// load time; index sections are sorted `key \t value` lines searched in place.
struct OsTable {
    body: &'static str,
    entries: usize,
    /// start of each section (SEC_*), then the end of the last one
    sec: [usize; 10],
}

pub struct Table {
    oses: HashMap<String, OsTable>,
}

/// File extension, lowercased: a known double extension (`tar.gz`) or the part after the last dot.
/// Same rule as `file_ext()` in scripts/build-lookup.py.
fn file_ext(v: &str) -> Option<String> {
    const DOUBLE: &[&str] = &["tar.gz", "tar.xz", "tar.bz2", "tar.zst"];
    let base = v.rsplit('/').next().unwrap_or(v).to_ascii_lowercase();
    if let Some(d) = DOUBLE
        .iter()
        .find(|d| base.len() > d.len() + 1 && base.ends_with(&format!(".{d}")))
    {
        return Some(d.to_string());
    }
    let (stem, ext) = base.rsplit_once('.')?;
    (!stem.is_empty() && !ext.is_empty() && ext.chars().all(|c| c.is_ascii_alphanumeric()))
        .then(|| ext.to_string())
}

/// The line starting at byte `off` of `s`.
fn line_at(s: &'static str, off: usize) -> &'static str {
    let rest = s.get(off..).unwrap_or("");
    rest.split('\n').next().unwrap_or("")
}

/// Binary search for `key` in sorted `key \t value` lines; returns the value.
fn bsearch(sec: &'static str, key: &str) -> Option<&'static str> {
    let b = sec.as_bytes();
    let (mut lo, mut hi) = (0, b.len());
    while lo < hi {
        let mid = (lo + hi) / 2;
        let start = b[lo..mid]
            .iter()
            .rposition(|&c| c == b'\n')
            .map_or(lo, |i| lo + i + 1);
        let end = b[start..]
            .iter()
            .position(|&c| c == b'\n')
            .map_or(b.len(), |i| start + i);
        let line = &sec[start..end];
        let (k, v) = line.split_once('\t').unwrap_or((line, ""));
        match k.cmp(key) {
            std::cmp::Ordering::Equal => return Some(v),
            std::cmp::Ordering::Less => lo = end + 1,
            std::cmp::Ordering::Greater => hi = start,
        }
    }
    None
}

impl OsTable {
    fn section(&self, i: usize) -> &'static str {
        self.body.get(self.sec[i]..self.sec[i + 1]).unwrap_or("")
    }

    /// Phrasing offsets stored under `key` in index section `i`.
    fn ids(&self, i: usize, key: &str) -> Vec<usize> {
        let key = escape(key);
        bsearch(self.section(i), &key)
            .map(|v| v.split(',').filter_map(|x| x.parse().ok()).collect())
            .unwrap_or_default()
    }

    fn df(&self, k: &str) -> Option<usize> {
        bsearch(self.section(SEC_D), &escape(k)).and_then(|v| v.parse().ok())
    }

    fn entry(&self, off: usize) -> Entry {
        let f: Vec<&'static str> = line_at(self.section(SEC_E), off).split('\t').collect();
        let get = |i: usize| unescape(f.get(i).copied().unwrap_or(""));
        let mut slot_names = Vec::new();
        let mut exts = HashMap::new();
        let slots = get(4);
        for (k, v) in slots.split(';').filter_map(|kv| kv.split_once('=')) {
            slot_names.push(k.to_string());
            if let Some(("arg", list)) = v.split_once(':') {
                exts.insert(
                    k.to_string(),
                    list.split(',')
                        .map(|s| s.trim().to_ascii_lowercase())
                        .collect(),
                );
            }
        }
        Entry {
            id: get(0),
            command: get(1),
            safety: get(2),
            explanation: get(3),
            slot_names,
            exts,
        }
    }

    fn phrasing(&self, off: usize) -> Option<Phr> {
        let f: Vec<&'static str> = line_at(self.section(SEC_P), off).splitn(5, '\t').collect();
        if f.len() < 5 {
            return None;
        }
        Some(Phr {
            entry: f[0].parse().ok()?,
            has_slots: f[1].contains('s'),
            soft: unescape(f[3]),
            norm: decode_norm(f[4])?,
        })
    }

    fn weight(&self, k: &str) -> f32 {
        let n = self.entries.max(1) as f32;
        match self.df(k) {
            Some(d) => (1.0 + n / d.max(1) as f32).ln(),
            None => (1.0 + n).ln(),
        }
    }

    fn hit(
        &self,
        p: &Phr,
        vals: &HashMap<String, String>,
        score: f32,
        how: &'static str,
    ) -> Option<Hit> {
        let e = self.entry(p.entry);
        let mut command = e.command.to_string();
        let mut explanation = e.explanation.to_string();
        for name in &e.slot_names {
            let pat = format!("{{{name}}}");
            if command.contains(&pat) || explanation.contains(&pat) {
                let mut v = vals.get(name)?.as_str(); // never apply a template with a missing slot
                // `s/a/b/` can't take a path, and `./{x}` and `https://{x}` say the start already.
                if v.contains('/')
                    && command.contains("s/")
                    && command.contains(&format!("/{pat}/"))
                {
                    return None;
                }
                for start in ["./", "https://"] {
                    if command.contains(&format!("{start}{pat}")) {
                        v = v.strip_prefix(start).unwrap_or(v);
                    }
                }
                command = command.replace(&pat, v);
                explanation = explanation.replace(&pat, v);
            }
        }
        Some(Hit {
            id: e.id.to_string(),
            command,
            safety: e.safety.to_string(),
            explanation,
            score,
            how,
        })
    }

    /// Is `r` an acceptable value for slot `name` of `kind` in entry `e`?
    fn accept(&self, e: &Entry, name: &str, kind: Kind, r: &Tok) -> bool {
        if r.cut || !kind.accepts(r) || !valid_value(name, &r.raw) || is_ordinal(&r.raw) {
            return false;
        }
        // A name slot never takes a generic word, nor a word several table entries use
        // ("install updates", "kill process"): such requests are more likely a different task.
        if matches!(kind, Kind::Word | Kind::Any) && r.class == Class::Word {
            let typed = r.raw.to_lowercase();
            let typed = typed.as_str();
            let listed = |w: &str| is_soft_word(w) || is_negation(w) || is_blocked_value(w);
            if listed(typed)
                || listed(&r.norm) && typed == r.norm
                || self.df(r.norm.as_ref()).is_some_and(|d| d >= 4)
            {
                return false;
            }
        }
        if let Some(allowed) = e.exts.get(name)
            && !allowed
                .iter()
                .any(|a| file_ext(&r.raw).is_some_and(|x| x == *a))
        {
            return false;
        }
        true
    }

    /// Slot values by position (same length sequences).
    fn fill_ordered(&self, p: &Phr, tpl: &[&Tok], req: &[&Tok]) -> Option<HashMap<String, String>> {
        if tpl.len() != req.len() {
            return None;
        }
        let e = self.entry(p.entry);
        let mut vals = HashMap::new();
        for (t, r) in tpl.iter().zip(req) {
            match &t.slot {
                Some((name, kind)) => {
                    let value = slot_value(t, r)?;
                    let r = &value;
                    if !self.accept(&e, name, *kind, r) {
                        return None;
                    }
                    if let Some(old) = vals.insert(name.to_string(), r.raw.clone())
                        && old != r.raw
                    {
                        return None;
                    }
                }
                None => {
                    // "delete folder {dir}" must not take "delete __pycache__ folders" (all of them)
                    if t.class != r.class || t.norm != r.norm || t.plural != r.plural {
                        return None;
                    }
                }
            }
        }
        Some(vals)
    }

    /// Slot values by class (template has at most one slot per class; the request must have
    /// exactly that many num/arg tokens of each class).
    fn fill_by_class(&self, p: &Phr, req: &[&Tok]) -> Option<HashMap<String, String>> {
        let e = self.entry(p.entry);
        let mut vals = HashMap::new();
        let req_num: Vec<&&Tok> = req.iter().filter(|t| t.class == Class::Num).collect();
        let req_arg: Vec<&&Tok> = req.iter().filter(|t| t.class == Class::Arg).collect();
        let mut want_num = 0;
        let mut want_arg = 0;
        for t in &p.norm.toks {
            if let Some((name, kind)) = &t.slot {
                let src = match kind {
                    Kind::Num => {
                        want_num += 1;
                        &req_num
                    }
                    Kind::Arg => {
                        want_arg += 1;
                        &req_arg
                    }
                    Kind::Word | Kind::Any => return None,
                };
                let v = src.first()?;
                if !self.accept(&e, name, *kind, v) {
                    return None;
                }
                vals.insert(name.to_string(), v.raw.clone());
            }
        }
        (req_num.len() == want_num && req_arg.len() == want_arg).then_some(vals)
    }

    /// Several candidate phrasings: a hit only if every one that fits gives the same command
    /// (the first candidate's score/how is reported).
    /// Some(None) = candidates fit but disagree (ambiguous); None = nothing fits.
    fn agree(
        &self,
        cands: impl IntoIterator<Item = (Phr, HashMap<String, String>, f32, &'static str)>,
    ) -> Option<Option<Hit>> {
        let mut best: Option<Hit> = None;
        for (p, vals, score, how) in cands {
            let Some(h) = self.hit(&p, &vals, score, how) else {
                continue;
            };
            match &best {
                None => best = Some(h),
                Some(b) if b.command == h.command => {}
                Some(_) => return Some(None),
            }
        }
        best.map(Some)
    }

    /// Phrasings stored under `key` in section `i`.
    fn phrasings<'a>(&'a self, i: usize, key: &str) -> impl Iterator<Item = Phr> + use<'a> {
        self.ids(i, key)
            .into_iter()
            .filter_map(|off| self.phrasing(off))
    }

    /// Ordered-template candidates (any slot kinds) for the request's content words.
    fn ordered_fits<'a>(
        &'a self,
        cont: &'a [&'a Tok],
    ) -> impl Iterator<Item = (Phr, HashMap<String, String>, f32, &'static str)> + 'a {
        // A template's anchor word must appear as a literal word of the request.
        let mut anchors: Vec<&str> = cont
            .iter()
            .filter(|t| t.class == Class::Word)
            .map(|t| t.norm.as_ref())
            .collect();
        anchors.sort_unstable();
        anchors.dedup();
        anchors.push("");
        let n = cont.len();
        anchors
            .into_iter()
            .flat_map(move |a| self.phrasings(SEC_OT, &format!("{n} {a}")))
            .filter_map(move |p| {
                let tpl = content(&p.norm.toks);
                let vals = self.fill_ordered(&p, &tpl, cont)?;
                Some((p, vals, 0.95, "template"))
            })
    }

    fn find(&self, n: &Norm) -> Option<Hit> {
        let all: Vec<&Tok> = n.toks.iter().collect();
        if all.is_empty() {
            return None;
        }
        let cont = content(&n.toks);
        let has_args = all.iter().any(|t| t.class != Class::Word);
        let none = HashMap::new;

        // 1. exact phrase (no slots)
        let exact: Vec<Phr> = self.phrasings(SEC_XL, &joined(&all, false)).collect();
        if !exact.is_empty() {
            return self.agree(exact.into_iter().map(|p| (p, none(), 1.0, "exact")))?;
        }

        if has_args {
            // 1-3 with slots: every template that fits (exact, same words, ordered) must agree,
            // so an `arg` template and a name template of different entries can't race.
            let mut cands = Vec::new();
            cands.extend(self.phrasings(SEC_XT, &joined(&all, true)).filter_map(|p| {
                let tpl: Vec<&Tok> = p.norm.toks.iter().collect();
                let vals = self.fill_ordered(&p, &tpl, &all)?;
                Some((p, vals, 1.0, "exact"))
            }));
            if n.negated {
                return self.agree(cands)?;
            }
            cands.extend(
                self.phrasings(SEC_ST, &set_key(&cont, true))
                    .filter_map(|p| {
                        let vals = self.fill_by_class(&p, &cont)?;
                        Some((p, vals, 0.97, "words"))
                    }),
            );
            cands.extend(self.ordered_fits(&cont));
            if let Some(r) = self.agree(cands) {
                return r;
            }
        } else {
            if n.negated || cont.is_empty() {
                return None;
            }
            // 2. same content words
            let same: Vec<Phr> = self.phrasings(SEC_SL, &set_key(&cont, false)).collect();
            if !same.is_empty() {
                // One content word says little ("what folder am I in" vs "what's in this folder"):
                // then the request's other words must all appear in the phrasing too.
                let soft: Vec<&str> = all
                    .iter()
                    .filter(|t| t.is_soft())
                    .map(|t| t.norm.as_ref())
                    .collect();
                let ok = |p: &Phr| {
                    cont.len() > 1 || soft.iter().all(|w| p.soft.split(' ').any(|x| x == *w))
                };
                let same: Vec<Phr> = same.into_iter().filter(ok).collect();
                if !same.is_empty() {
                    return self.agree(same.into_iter().map(|p| (p, none(), 0.97, "words")))?;
                }
                if cont.len() == 1 {
                    return None;
                }
            }
            // 3. ordered templates (name slots)
            if let Some(r) = self.agree(self.ordered_fits(&cont)) {
                return r;
            }
        }
        if cont.is_empty() || cont.len() > FUZZY_MAX_WORDS {
            return None;
        }

        // 4. fuzzy
        let req_keys: HashSet<&str> = cont.iter().map(|t| t.key(true)).collect();
        // Unknown words in the request may be arguments we can't place.
        if req_keys
            .iter()
            .any(|k| !k.starts_with('<') && self.df(k).is_none())
        {
            return None;
        }
        let mut offs: Vec<usize> = req_keys.iter().flat_map(|k| self.ids(SEC_IV, k)).collect();
        offs.sort_unstable();
        offs.dedup();
        let mut weights: HashMap<&str, f32> =
            req_keys.iter().map(|k| (*k, self.weight(k))).collect();
        let req_w: f32 = weights.values().sum();
        let mut scored: Vec<(f32, Phr)> = Vec::new();
        for off in offs {
            let Some(p) = self.phrasing(off) else {
                continue;
            };
            let pk: HashSet<String> = content(&p.norm.toks)
                .iter()
                .map(|t| t.key(false).to_string())
                .collect();
            let pk: HashSet<&str> = pk.iter().map(|s| s.as_str()).collect();
            // Vetoes: polarity words must agree; request placeholders must be used by the template.
            let veto = req_keys
                .symmetric_difference(&pk)
                .any(|k| is_critical(k) || k.starts_with('<'));
            if veto {
                continue;
            }
            let inter: f32 = req_keys.intersection(&pk).map(|k| weights[k]).sum();
            let mut pw = 0.0;
            for k in &pk {
                pw += match weights.get(k) {
                    Some(w) => *w,
                    None => self.weight(k),
                };
            }
            let union = req_w + pw - inter;
            if union <= 0.0 {
                continue;
            }
            scored.push((inter / union, p));
        }
        weights.clear();
        scored.sort_by(|a, b| b.0.total_cmp(&a.0));
        let best = scored.first()?.0;
        if best < FUZZY_MIN {
            return None;
        }
        let bcmd = self.entry(scored[0].1.entry).command.into_owned();
        let second = scored
            .iter()
            .skip(1)
            .find(|(_, p)| p.entry != scored[0].1.entry && self.entry(p.entry).command != bcmd)
            .map(|s| s.0)
            .unwrap_or(0.0);
        if best - second < FUZZY_MARGIN {
            return None;
        }
        let (score, p) = scored.swap_remove(0);
        let vals = if p.has_slots {
            self.fill_by_class(&p, &cont)?
        } else {
            HashMap::new()
        };
        self.hit(&p, &vals, score, "fuzzy")
    }
}

/// The request token as a slot value: itself, or with the template's prefix/suffix removed
/// (`{log}.gz` + `app.log.gz` -> `app.log`).
fn slot_value<'a>(t: &Tok, r: &'a Tok) -> Option<Cow<'a, Tok>> {
    let Some((pre, suf)) = &t.affix else {
        return Some(Cow::Borrowed(r));
    };
    let lower = r.raw.to_lowercase();
    if lower.len() != r.raw.len()
        || lower.len() <= pre.len() + suf.len()
        || !lower.starts_with(pre.as_ref())
        || !lower.ends_with(suf.as_ref())
    {
        return None;
    }
    let v = &r.raw[pre.len()..r.raw.len() - suf.len()];
    let class = if v.bytes().all(|b| b.is_ascii_digit()) {
        Class::Num
    } else if v.starts_with('-') || v.contains(['.', '/', '~', '@', ':']) {
        Class::Arg
    } else {
        Class::Word
    };
    Some(Cow::Owned(Tok {
        norm: Cow::Owned(v.to_lowercase()),
        raw: v.to_string(),
        class,
        slot: None,
        plural: false,
        affix: None,
        cut: r.cut,
    }))
}

/// "remove the 1st dir" names a position, not a directory.
fn is_ordinal(v: &str) -> bool {
    let l = v.to_ascii_lowercase();
    let digits = l.trim_end_matches(char::is_alphabetic);
    !digits.is_empty()
        && digits.bytes().all(|b| b.is_ascii_digit())
        && ["st", "nd", "rd", "th"].contains(&&l[digits.len()..])
}

/// Slot values go into the command unquoted: allow only a shell-safe character set.
fn valid_value(name: &str, v: &str) -> bool {
    if v.is_empty() || v.len() > 200 || v.starts_with('-') {
        return false;
    }
    if !v
        .chars()
        .all(|c| c.is_ascii_alphanumeric() || "._/~+@:,=%-".contains(c))
    {
        return false;
    }
    if name == "port" {
        return v.parse::<u32>().is_ok_and(|p| (1..=65535).contains(&p));
    }
    true
}

impl Table {
    /// Read the OS headers of a compiled table.
    fn from_text(text: &'static str) -> anyhow::Result<Table> {
        let mut oses = HashMap::new();
        let mut pos = 0;
        for line in text.split_inclusive('\n') {
            pos += line.len();
            let line = line.trim_end_matches('\n');
            if line == "#" {
                break;
            }
            let f: Vec<&str> = line.split('\t').collect();
            anyhow::ensure!(
                f.len() == 13 && f[0] == "O",
                "bad compiled lookup table header: {line:?}"
            );
            let mut sec = [0usize; 10];
            for (i, v) in f[3..].iter().enumerate() {
                sec[i] = v.parse()?;
            }
            oses.insert(
                f[1].to_string(),
                OsTable {
                    body: "",
                    entries: f[2].parse()?,
                    sec,
                },
            );
        }
        let body = text.get(pos..).unwrap_or("");
        for t in oses.values_mut() {
            anyhow::ensure!(
                t.sec.windows(2).all(|w| w[0] <= w[1]) && t.sec[9] <= body.len(),
                "bad compiled lookup table offsets"
            );
            t.body = body;
        }
        Ok(Table { oses })
    }

    /// A table from lookup.json text (compiled at load time; the text lives for the process).
    pub fn parse(json: &str) -> anyhow::Result<Table> {
        Table::from_text(Box::leak(compile_json(json)?.into_boxed_str()))
    }

    /// The embedded table (compiled by build.rs).
    pub fn embedded() -> Table {
        Table::from_text(PRE).expect("embedded lookup table")
    }

    pub fn find(&self, os: &str, request: &str) -> Option<Hit> {
        let t = self.oses.get(os)?;
        let n = normalize_with(request, None)?;
        t.find(&n)
    }

    /// (os, entries, phrasings) for diagnostics.
    #[allow(dead_code)]
    pub fn stats(&self) -> Vec<(String, usize, usize)> {
        let mut v: Vec<_> = self
            .oses
            .iter()
            .map(|(k, t)| (k.clone(), t.entries, t.section(SEC_P).lines().count()))
            .collect();
        v.sort();
        v
    }
}

/// The table in use: `$SHELP_LOOKUP_FILE` if set, else the embedded one. Parsed once.
pub fn table() -> anyhow::Result<&'static Table> {
    static T: OnceLock<Result<Table, String>> = OnceLock::new();
    let r =
        T.get_or_init(
            || match std::env::var_os("SHELP_LOOKUP_FILE").filter(|v| !v.is_empty()) {
                Some(p) => std::fs::read_to_string(&p)
                    .map_err(|e| format!("cannot read lookup table {}: {e}", p.to_string_lossy()))
                    .and_then(|s| {
                        Table::parse(&s).map_err(|e| {
                            format!("invalid lookup table {}: {e}", p.to_string_lossy())
                        })
                    }),
                None => Ok(Table::embedded()),
            },
        );
    r.as_ref().map_err(|e| anyhow::anyhow!("{e}"))
}

/// Look the request up for `os` (see `detect::OS_NAMES`).
///
/// "debian" and "macos" hold the v2 entries and come first on these systems. The others hold the v3
/// tasks: what is the same everywhere ("shared"), on every Linux but Alpine ("gnu"), and the rest
/// per system. The best match of these wins, the more specific table first. Where nothing matches,
/// an old Debian entry counts on another Linux if it works there too.
pub fn find(os: &str, request: &str) -> anyhow::Result<Option<Hit>> {
    let t = table()?;
    let layers: &[&str] = match os {
        "macos" => &["macos+", "shared"],
        "debian" => &["debian+", "gnu", "shared"],
        "alpine" => &["alpine", "shared"],
        _ => &[os, "gnu", "shared"],
    };
    let ok = |h: &Hit| !renamed(os, &h.command);
    if matches!(os, "macos" | "debian")
        && let Some(h) = t.find(os, request)
    {
        return Ok(Some(h).filter(ok));
    }
    let mut best: Option<Hit> = None;
    for h in layers.iter().filter_map(|l| t.find(l, request)) {
        if best.as_ref().is_none_or(|b| h.score > b.score) {
            best = Some(h);
        }
    }
    let old = || {
        t.find("debian", request)
            .filter(|h| works_on(&h.command, os))
    };
    Ok(best
        .or_else(|| {
            if os == "macos" || os == "debian" {
                None
            } else {
                old()
            }
        })
        .filter(ok))
}

/// `os name name ...` per line: programs and services whose package or service is called something
/// else there ("docker" is docker.io on Debian). The table would repeat the name; the model knows
/// many of the real ones. Written by scripts/v3-catalog.py.
const RENAMED: &str = include_str!("../data/renamed.txt");

/// The command names a package or a service by a name that this system does not use.
fn renamed(os: &str, command: &str) -> bool {
    const MANAGERS: &[&str] = &[
        "apt",
        "apk",
        "dnf",
        "zypper",
        "pacman",
        "rpm",
        "systemctl",
        "journalctl",
        "rc-service",
        "rc-update",
    ];
    let words: Vec<&str> = command.split_whitespace().collect();
    if words.contains(&"errors") {
        return true; // "errors in the logs": not a service
    }
    words.iter().any(|w| MANAGERS.contains(w))
        && RENAMED
            .lines()
            .filter_map(|l| l.split_once(' '))
            .filter(|(name, _)| *name == os)
            .flat_map(|(_, names)| names.split(' '))
            .any(|n| words.contains(&n))
}

/// Words in the table's commands that only Debian and Ubuntu have, or that differ elsewhere.
const DEBIAN_ONLY: &[&str] = &[
    "apt",
    "dpkg",
    "ufw",
    "adduser",
    "lsb_release",
    "iwgetid",
    "/media/",
    "hostname -I",
    "-aG sudo",
];

/// Programs of Alpine, or ones that people install themselves and that are the same everywhere.
const ALPINE: &[&str] = &[
    "7z",
    "awk",
    "base64",
    "basename",
    "cargo",
    "cat",
    "cd",
    "chmod",
    "clear",
    "cp",
    "crontab",
    "curl",
    "cut",
    "date",
    "df",
    "dig",
    "docker",
    "du",
    "echo",
    "export",
    "find",
    "free",
    "gh",
    "git",
    "go",
    "grep",
    "gunzip",
    "gzip",
    "head",
    "id",
    "jq",
    "kill",
    "less",
    "ln",
    "ls",
    "make",
    "md5sum",
    "mkdir",
    "mv",
    "nano",
    "node",
    "nproc",
    "npm",
    "npx",
    "openssl",
    "passwd",
    "ping",
    "pkill",
    "printenv",
    "printf",
    "pwd",
    "python3",
    "rm",
    "rmdir",
    "rsync",
    "scp",
    "sed",
    "sha256sum",
    "sort",
    "source",
    "sqlite3",
    "ssh",
    "ssh-keygen",
    "stat",
    "tac",
    "tail",
    "tar",
    "tmux",
    "top",
    "touch",
    "tr",
    "uname",
    "uniq",
    "unzip",
    "uptime",
    "wc",
    "wget",
    "which",
    "whoami",
    "zip",
];

/// Of [`ALPINE`], the ones that are not BusyBox: their long options work.
const NOT_BUSYBOX: &[&str] = &[
    "7z", "cargo", "curl", "docker", "gh", "git", "go", "jq", "make", "node", "npm", "npx",
    "openssl", "python3", "rsync", "sqlite3", "ssh", "tmux", "zip",
];

fn works_on(command: &str, os: &str) -> bool {
    if DEBIAN_ONLY.iter().any(|w| command.contains(w)) {
        return false;
    }
    let systemd = [
        "systemctl",
        "journalctl",
        "timedatectl",
        "resolvectl",
        "loginctl",
        "systemd-",
    ]
    .iter()
    .any(|w| command.contains(w));
    if os == "linux" {
        // Void, Gentoo and others can do without systemd.
        return !systemd || std::path::Path::new("/run/systemd/system").exists();
    }
    if os != "alpine" {
        return true;
    }
    // BusyBox has fewer options, and no `date -d yesterday`; `.bashrc` is for bash.
    let other = [
        ".bashrc", "$SHELL", "-printf", "-size", "date -d ", "sudo ", "ubuntu",
    ];
    !other.iter().any(|w| command.contains(w))
        && command
            .split([';', '|', '&'])
            .filter(|part| !part.trim().is_empty())
            .all(|part| {
                let program = part.split_whitespace().next().unwrap_or("");
                ALPINE.contains(&program)
                    && (NOT_BUSYBOX.contains(&program) || !part.contains(" --"))
            })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn other_linux_systems() {
        let has = |os, request| find(os, request).unwrap().is_some();
        for os in ["debian", "arch", "fedora", "opensuse", "alpine", "linux"] {
            assert!(has(os, "git status"), "{os}");
            assert!(!has(os, "install docker") || os != "debian"); // the package is docker.io
        }
        for (os, request, want) in [
            ("debian", "install htop", "sudo apt install htop"),
            ("arch", "install htop", "sudo pacman -S htop"),
            ("fedora", "install htop", "sudo dnf install htop"),
            ("opensuse", "install htop", "sudo zypper install htop"),
            ("alpine", "install htop", "doas apk add htop"),
            ("macos", "install htop", "brew install htop"),
            ("fedora", "restart nginx", "sudo systemctl restart nginx"),
            ("alpine", "restart nginx", "doas rc-service nginx restart"),
            (
                "debian",
                "delete all stopped containers",
                "docker container prune",
            ),
            (
                "alpine",
                "delete all stopped containers",
                "docker container prune",
            ),
            ("debian", "stop nginx", "sudo systemctl stop nginx"),
            ("arch", "run ./backup.sh", "./backup.sh"),
        ] {
            let hit = find(os, request).unwrap();
            assert_eq!(
                hit.map(|h| h.command).as_deref(),
                Some(want),
                "{os}: {request}"
            );
        }
        // sed's `/` would end the pattern early
        assert!(!has(
            "debian",
            "replace http://a.com with http://b.com in notes.txt"
        ));
        for (command, os, ok) in [
            ("sudo systemctl restart nginx", "fedora", true),
            ("sudo systemctl restart nginx", "alpine", false),
            ("sudo usermod -aG sudo sam", "arch", false),
            ("sudo usermod -aG docker $USER", "arch", true),
            ("du -h --max-depth=1 . | sort -rh", "alpine", false),
            ("git log --oneline -n 20", "alpine", true),
            ("du -sh * | sort -rh | head -n 20", "alpine", true),
            ("find . -type f -printf '%s %p\\n'", "alpine", false),
            ("ps aux --sort=-%cpu | head -n 10", "alpine", false),
        ] {
            assert_eq!(works_on(command, os), ok, "{os}: {command}");
        }
    }

    const FIXTURE: &str = include_str!("../tests/fixtures/lookup.json");

    fn fx() -> &'static Table {
        static T: OnceLock<Table> = OnceLock::new();
        T.get_or_init(|| Table::parse(FIXTURE).unwrap())
    }

    #[track_caller]
    fn hit(os: &str, req: &str, cmd: &str) {
        match fx().find(os, req) {
            Some(h) => assert_eq!(h.command, cmd, "{req:?} matched {} via {}", h.id, h.how),
            None => panic!("{req:?} did not match (want {cmd:?})"),
        }
    }

    #[track_caller]
    fn miss(os: &str, req: &str) {
        if let Some(h) = fx().find(os, req) {
            panic!(
                "{req:?} should go to the model, matched {} ({}) via {} score {}",
                h.id, h.command, h.how, h.score
            );
        }
    }

    #[test]
    fn normalisation() {
        assert_eq!(
            normalize("Please, how do I list ALL the files?"),
            ["show", "all", "the", "file"]
        );
        assert_eq!(normalize("what's my IP address"), ["what", "my", "ip"]);
        assert_eq!(
            normalize("can you show me the directories"),
            ["show", "me", "the", "folder"]
        );
        assert_eq!(normalize("delete notes.txt."), ["delete", "notes.txt"]);
        assert_eq!(normalize("cd .."), ["cd", ".."]);
        assert_eq!(normalize("running processes"), ["running", "process"]);
        assert_eq!(normalize("clear the caches"), ["clear", "the", "cache"]);
        assert_eq!(normalize("list git branches"), ["show", "git", "branch"]);
        assert_eq!(
            normalize("command to remove empty folders in terminal"),
            ["delete", "empty", "folder"]
        );
        assert_eq!(normalize("ps aux"), ["ps", "aux"]);
        assert_eq!(
            normalize("search for \"hello world\""),
            ["search", "for", "hello world"]
        );
        let n = normalize_with("don't show hidden files", None).unwrap();
        assert!(n.negated);
    }

    #[test]
    fn stemming() {
        for (a, b) in [
            ("files", "file"),
            ("processes", "process"),
            ("directories", "directory"),
            ("boxes", "box"),
            ("branches", "branch"),
            ("status", "status"),
            ("address", "address"),
            ("aliases", "alias"),
            ("ls", "ls"),
            ("logs", "log"),
            ("services", "service"),
        ] {
            assert_eq!(stem(a), b, "{a}");
        }
    }

    #[test]
    fn exact_and_words() {
        hit("debian", "what is my ip address", "hostname -I");
        hit("macos", "what is my ip address", "ipconfig getifaddr en0");
        hit("debian", "What's my IP?", "hostname -I");
        hit("debian", "please show me my local ip", "hostname -I");
        hit("debian", "list files", "ls -lh");
        hit("debian", "how do I list the files in this folder", "ls -lh");
    }

    #[test]
    fn slots() {
        hit(
            "debian",
            "kill the process on port 3000",
            "fuser -k 3000/tcp",
        );
        hit(
            "macos",
            "kill the process on port 8080",
            "lsof -ti tcp:8080 | xargs kill",
        );
        hit("debian", "kill process on port 5173", "fuser -k 5173/tcp");
        hit(
            "debian",
            "show files older than 7 days",
            "find . -type f -mtime +7",
        );
        hit(
            "debian",
            "show files newer than 3 days",
            "find . -type f -mtime -3",
        );
        hit("debian", "install htop", "sudo apt install htop");
        hit("macos", "install wget", "brew install wget");
        hit("debian", "delete notes.txt", "rm notes.txt");
        let h = fx()
            .find("debian", "kill the process on port 3000")
            .unwrap();
        assert_eq!(h.explanation, "Stops the process listening on port 3000.");
    }

    #[test]
    fn missing_or_bad_slots_never_apply() {
        miss("debian", "kill the process on port");
        miss("debian", "kill the process on port 99999");
        miss("debian", "remove the 1st dir");
        // the ':' may be part of the value: never drop it silently
        let h = Table::embedded().find("debian", "replace foo with https: in notes.txt");
        assert!(
            h.as_ref().is_none_or(|h| !h.command.contains("/https/")),
            "{h:?}"
        );
        assert!(
            is_ordinal("2nd") && is_ordinal("11TH") && !is_ordinal("2nd.txt") && !is_ordinal("th")
        );
        miss("debian", "install everything");
        miss("debian", "install all");
        miss("debian", "delete -rf");
        miss("debian", "delete notes.txt;reboot");
        miss("debian", "show files older than days");
        miss("debian", "kill the process on port 3000 and 8080");
    }

    #[test]
    fn false_positive_guards() {
        // older/newer must not swap
        hit(
            "debian",
            "list files older than 30 days",
            "find . -type f -mtime +30",
        );
        hit(
            "debian",
            "list files newer than 30 days",
            "find . -type f -mtime -30",
        );
        miss("debian", "delete all files");
        miss("debian", "delete files");
        miss("debian", "list all files except hidden");
        miss("debian", "don't list files");
        miss("debian", "show files without extensions");
        miss("debian", "what is my public ip address");
        miss("debian", "list files on the server");
        miss("debian", "kill the nginx process on port 3000");
        miss("debian", "list files and delete them");
        miss("debian", "make a new folder");
        miss("debian", "how much ram do I have");
        miss("macos", "uninstall wget");
    }

    #[test]
    fn unknown_os() {
        assert!(fx().find("windows", "list files").is_none());
    }

    const EMBEDDED_JSON: &str = include_str!("../data/lookup.json");

    #[test]
    fn embedded_table_parses() {
        let t = Table::embedded();
        let s = t.stats();
        assert!(s.iter().any(|(os, e, _)| os == "debian" && *e > 0), "{s:?}");
        assert!(s.iter().any(|(os, e, _)| os == "macos" && *e > 0), "{s:?}");
        // The embedded table answers the two reference requests like the model does.
        assert_eq!(
            t.find("debian", "what is my ip address").unwrap().command,
            "hostname -I"
        );
        assert_eq!(
            t.find("debian", "kill the process on port 3000")
                .unwrap()
                .command,
            "fuser -k 3000/tcp"
        );
        assert_eq!(
            t.find("macos", "kill the process on port 3000")
                .unwrap()
                .command,
            "lsof -ti tcp:3000 | xargs kill"
        );
        // "delete all files" is in the table (interactive rm); it must never answer "list all files".
        let del = t.find("debian", "delete all files").map(|h| h.command);
        assert!(
            del.as_deref().is_none_or(|c| c.starts_with("rm ")),
            "{del:?}"
        );
        let list = t.find("debian", "list all files").map(|h| h.command);
        assert!(
            list.as_deref().is_none_or(|c| !c.contains("rm ")),
            "{list:?}"
        );
    }

    #[test]
    fn precompiled_table_matches() {
        // build.rs output == what the app would compute from data/lookup.json
        assert_eq!(compile_json(EMBEDDED_JSON).unwrap(), PRE);
        let (a, b) = (Table::embedded(), Table::parse(EMBEDDED_JSON).unwrap());
        assert_eq!(a.stats(), b.stats());
        for r in [
            "what is my ip address",
            "kill the process on port 3000",
            "install htop",
            "extract backup.tar.gz",
            "show git status",
        ] {
            assert_eq!(a.find("debian", r), b.find("debian", r), "{r}");
        }
    }

    #[test]
    fn latency() {
        let t0 = std::time::Instant::now();
        let t = Table::embedded();
        t.find("debian", "x");
        let load = t0.elapsed();
        let t0 = std::time::Instant::now();
        let j = Table::parse(EMBEDDED_JSON).unwrap();
        j.find("debian", "x");
        let load_json = t0.elapsed();
        let reqs = [
            "what is my ip address",
            "kill the process on port 3000",
            "please make me a sandwich now",
            "show files older than 7 days",
        ];
        for r in reqs {
            let c = std::time::Instant::now();
            t.find("debian", r);
            let cold = c.elapsed();
            let w = std::time::Instant::now();
            for _ in 0..50 {
                std::hint::black_box(t.find("debian", r));
            }
            eprintln!("  {r:?}: first {cold:?}, then {:?}", w.elapsed() / 50);
        }
        let t1 = std::time::Instant::now();
        let n = 200;
        for _ in 0..n {
            for r in reqs {
                std::hint::black_box(t.find("debian", r));
            }
        }
        let per = t1.elapsed() / (n * reqs.len() as u32);
        eprintln!(
            "lookup: load+index one OS {load:?} (from JSON at runtime: {load_json:?}), per request {per:?}, embedded {} bytes (json {} bytes)",
            PRE.len(),
            EMBEDDED_JSON.len()
        );
    }

    /// Load cost of a bigger table through the pre-tokenised path:
    /// `SHELP_LOOKUP_SCALE=/path/lookup.json cargo test --release lookup_scale -- --ignored --nocapture`
    #[test]
    #[ignore]
    fn lookup_scale() {
        let json = std::fs::read_to_string(
            std::env::var("SHELP_LOOKUP_SCALE").expect("set SHELP_LOOKUP_SCALE"),
        )
        .unwrap();
        let pre: &'static str = Box::leak(compile_json(&json).unwrap().into_boxed_str());
        for _ in 0..3 {
            let t0 = std::time::Instant::now();
            let t = Table::from_text(pre).unwrap();
            let h = t.find("debian", "what is my ip address");
            eprintln!(
                "scale: {} bytes pre-tokenised, load+index one OS {:?}, hit {:?}",
                pre.len(),
                t0.elapsed(),
                h.map(|h| h.command)
            );
        }
    }

    /// Coverage / false-match report on a holdout file written by build-lookup.py:
    /// `SHELP_LOOKUP_HOLDOUT=app/data/lookup_holdout.jsonl cargo test --release lookup_holdout -- --ignored --nocapture`
    #[test]
    #[ignore]
    fn lookup_holdout() {
        #[derive(Deserialize)]
        struct Row {
            os: String,
            request: String,
            #[serde(default)]
            task_id: String,
            #[serde(default)]
            command: Option<String>,
            #[serde(default)]
            kind: String,
            #[serde(default)]
            alternatives: Vec<String>,
        }
        let path = std::env::var("SHELP_LOOKUP_HOLDOUT").expect("set SHELP_LOOKUP_HOLDOUT");
        let text = std::fs::read_to_string(&path).unwrap();
        let mut by_kind: HashMap<String, (usize, usize, usize)> = HashMap::new(); // rows, hits ok, wrong
        let mut wrong = Vec::new();
        for line in text.lines().filter(|l| !l.trim().is_empty()) {
            let r: Row = serde_json::from_str(line).unwrap();
            let e = by_kind.entry(r.kind.clone()).or_default();
            e.0 += 1;
            if let Some(h) = find(&r.os, &r.request).unwrap() {
                let ok = r.command.as_deref() == Some(h.command.as_str())
                    || r.alternatives.contains(&h.command);
                if ok {
                    e.1 += 1;
                } else {
                    e.2 += 1;
                    wrong.push(format!(
                        "[{}] {} {:?} -> {} ({}, {} {:.2}) want {:?} ({})",
                        r.kind,
                        r.os,
                        r.request,
                        h.command,
                        h.id,
                        h.how,
                        h.score,
                        r.command,
                        r.task_id
                    ));
                }
            }
        }
        let mut kinds: Vec<_> = by_kind.into_iter().collect();
        kinds.sort();
        for (k, (n, ok, bad)) in kinds {
            eprintln!(
                "{k:>10}: {n} rows, lookup correct {ok} ({:.1}%), wrong {bad} ({:.2}%), to model {}",
                100.0 * ok as f64 / n as f64,
                100.0 * bad as f64 / n as f64,
                n - ok - bad
            );
        }
        for w in wrong.iter().take(60) {
            eprintln!("  {w}");
        }
        if std::env::var_os("SHELP_LOOKUP_SHOW_MISSES").is_some() {
            for line in text.lines().filter(|l| !l.trim().is_empty()) {
                let r: Row = serde_json::from_str(line).unwrap();
                if r.kind != "other" && find(&r.os, &r.request).unwrap().is_none() {
                    eprintln!(
                        "  miss [{}] {} {:?} ({})",
                        r.kind, r.os, r.request, r.task_id
                    );
                }
            }
        }
    }
}
