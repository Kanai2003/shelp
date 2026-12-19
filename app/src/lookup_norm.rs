//! Request/phrasing normalisation for the lookup table (see lookup.rs).
//!
//! Shared by the app and by build.rs, which pre-tokenises the embedded table at compile time
//! with exactly this code (so the two can never drift). std only.
#![allow(dead_code)]

use std::borrow::Cow;
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Class {
    /// Plain word (lowercased, stemmed).
    Word,
    /// All digits.
    Num,
    /// Path / file / host / url / flag-like token (has . / ~ @ : or starts with -).
    Arg,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    Num,
    Arg,
    /// A single plain word (package, process, branch name).
    Word,
    /// A plain word or a path (folder names like `src` or `~/Desktop`).
    Any,
}

impl Kind {
    pub fn parse(s: &str) -> Option<Kind> {
        match s {
            "num" => Some(Kind::Num),
            "arg" | "addr" => Some(Kind::Arg),
            "word" | "name" => Some(Kind::Word),
            "any" | "path" => Some(Kind::Any),
            _ => None,
        }
    }
    pub fn placeholder(self) -> &'static str {
        match self {
            Kind::Num => "<num>",
            Kind::Arg => "<arg>",
            Kind::Word | Kind::Any => "<word>",
        }
    }
    pub fn accepts(self, t: &Tok) -> bool {
        match self {
            Kind::Num => t.class == Class::Num,
            Kind::Arg => t.class == Class::Arg,
            Kind::Word => t.class == Class::Word && !is_blocked_value(&t.norm),
            Kind::Any => matches!(t.class, Class::Word | Class::Arg) && !is_blocked_value(&t.norm),
        }
    }
}

#[derive(Debug, Clone, PartialEq)]
pub struct Tok {
    /// Comparison form: lowercased + stemmed word, digits, or the arg lowercased.
    pub norm: Cow<'static, str>,
    /// What the user typed (wrapping punctuation stripped), used to fill slots.
    pub raw: String,
    pub class: Class,
    /// Phrasing slot: (name, kind).
    pub slot: Option<(Cow<'static, str>, Kind)>,
    /// The word was a plural before stemming ("folders").
    pub plural: bool,
    /// Literal text around an embedded slot (`{log}.gz`, `v{ver}`): the request token must carry it.
    pub affix: Option<(Cow<'static, str>, Cow<'static, str>)>,
    /// Request token whose trailing ':' was stripped (it may be part of a value).
    pub cut: bool,
}

impl Tok {
    pub fn key(&self, placeholders: bool) -> &str {
        if let Some((_, k)) = &self.slot {
            return k.placeholder();
        }
        if placeholders {
            match self.class {
                Class::Num => return "<num>",
                Class::Arg => return "<arg>",
                Class::Word => {}
            }
        }
        &self.norm
    }
    /// `key(false)` without copying (borrowed for the pre-tokenised table).
    pub fn key_cow(&self) -> Cow<'static, str> {
        match &self.slot {
            Some((_, k)) => Cow::Borrowed(k.placeholder()),
            None => self.norm.clone(),
        }
    }

    pub fn is_soft(&self) -> bool {
        self.slot.is_none() && self.class == Class::Word && is_soft_word(&self.norm)
    }
}

/// Words ignored when comparing content (they rarely change which command is meant).
pub const SOFT: &[&str] = &[
    "a", "an", "the", "my", "me", "i", "is", "are", "am", "be", "do", "doe", "did", "it", "this",
    "that", "these", "those", "of", "in", "at", "for", "with", "by", "can", "could", "would",
    "will", "should", "you", "your", "we", "our", "u", "what", "whats", "there", "here", "now",
    "right", "some", "also", "so", "again", "ok", "okay", "hey", "kindly", "computer", "terminal",
    "command", "cmd", "linux", "ubuntu", "debian", "mac", "macos", "osx", "running", "and", "or",
    "then", "please", "want", "need", "like", "get", "see", "tell", "let", "show",
];

/// Words whose presence on only one side means a different task (fuzzy veto).
pub const CRITICAL: &[&str] = &[
    "older",
    "newer",
    "old",
    "new",
    "larger",
    "smaller",
    "largest",
    "smallest",
    "large",
    "small",
    "more",
    "less",
    "greater",
    "fewer",
    "than",
    "before",
    "after",
    "first",
    "last",
    "top",
    "bottom",
    "head",
    "tail",
    "start",
    "stop",
    "restart",
    "reload",
    "enable",
    "disable",
    "add",
    "delete",
    "install",
    "uninstall",
    "upgrade",
    "update",
    "downgrade",
    "kill",
    "create",
    "make",
    "compress",
    "extract",
    "unzip",
    "zip",
    "upload",
    "download",
    "to",
    "from",
    "into",
    "up",
    "down",
    "all",
    "hidden",
    "recursive",
    "recursively",
    "count",
    "how",
    "many",
    "much",
    "free",
    "used",
    "open",
    "close",
    "read",
    "write",
    "increase",
    "decrease",
    "public",
    "private",
    "local",
    "remote",
    "staged",
    "unstaged",
    "empty",
    "full",
    "undo",
    "copy",
    "move",
    "rename",
    "sort",
    "reverse",
    "insensitive",
    "sensitive",
    "lowercase",
    "uppercase",
    "lower",
    "upper",
    "only",
    "every",
    "each",
    "mute",
    "unmute",
    "on",
    "off",
    "global",
    "globally",
    "force",
    "hard",
    "soft",
    "dry",
    "today",
    "yesterday",
    "tomorrow",
    "week",
    "month",
    "year",
    "hour",
    "minute",
    "second",
    "day",
    "max",
    "min",
    "maximum",
    "minimum",
    "same",
    "different",
    "duplicate",
    "unique",
    "size",
    "space",
    "name",
    "permission",
    "except",
    "branch",
    "tag",
    "commit",
    "push",
    "pull",
    "merge",
    "file",
    "folder",
    "process",
    "port",
    "user",
    "password",
    "key",
    "service",
    "container",
    "image",
    "volume",
    "network",
    "disk",
    "memory",
    "cpu",
    "ip",
    "line",
    "word",
    "character",
    "log",
    "error",
];

/// Negations: only an exact phrase match is allowed when one appears.
pub const NEGATIONS: &[&str] = &[
    "not",
    "no",
    "dont",
    "doesnt",
    "didnt",
    "cant",
    "cannot",
    "wont",
    "isnt",
    "arent",
    "shouldnt",
    "never",
    "without",
    "except",
    "excluding",
    "exclude",
    "nor",
    "neither",
    "unless",
    "ignore",
    "ignoring",
    "skip",
    "skipping",
    "but",
    "instead",
];

/// Never accepted as a slot value.
pub const BLOCKED_VALUES: &[&str] = &[
    "all",
    "everything",
    "every",
    "any",
    "anything",
    "it",
    "them",
    "these",
    "those",
    "this",
    "that",
    "here",
    "there",
    "file",
    "folder",
    "stuff",
    "something",
    "thing",
    "my",
    "the",
    "a",
    "an",
    "process",
    "program",
    "app",
    "application",
    "server",
    "port",
    "package",
    "service",
    "container",
    "image",
    "branch",
    "one",
    "none",
    "nothing",
    "some",
    "other",
    "others",
    "current",
    "new",
    "old",
    "latest",
    "last",
    "first",
    "him",
    "her",
    "me",
    "us",
    "you",
    "please",
    "now",
    "to",
    "from",
    "and",
    "or",
    "of",
    "in",
    "on",
    "with",
    "for",
    "running",
    "sudo",
    "root",
    "system",
    "computer",
    "machine",
    "not",
    "no",
    // words with a special meaning that a name slot would get wrong
    "trash",
    "bin",
    "clipboard",
    "desktop",
    "downloads",
    "documents",
    "home",
    "wifi",
    "bluetooth",
    "internet",
    "network",
    "screen",
    "homebrew",
    "brew",
    "apt",
    "unused",
    "outdated",
    "broken",
    "installed",
    "everyone",
    "dependencies",
    "updates",
    "upgrades",
    "packages",
    "files",
    "folders",
    "logs",
    "cache",
    "temp",
    "tmp",
    "each",
    "both",
    "more",
    "less",
    "older",
    "newer",
    "top",
    "bottom",
    "today",
    "yesterday",
    "hidden",
    "empty",
    "large",
    "small",
    "largest",
    "smallest",
    "biggest",
    "big",
    "recent",
    "recently",
    "up",
    "down",
    "on",
    "off",
    "folder",
    "directory",
    "dir",
    "process",
    "processes",
    "port",
    "ports",
];

/// Too vague to anchor a name slot on their own.
pub const WEAK_ANCHORS: &[&str] = &[
    "add", "set", "up", "use", "run", "open", "new", "make", "start", "do", "have", "help", "try",
    "find", "show", "list", "check", "is", "to", "how", "about", "where", "go", "put", "give",
    "turn", "on", "off", "which", "what", "path", "location", "version", "info", "about",
    "details",
];

/// Filler phrases removed anywhere in the request (longest first is enforced at use).
pub const FILLERS: &[&str] = &[
    "what is the command to",
    "what is the command for",
    "whats the command to",
    "what command do i use to",
    "what command",
    "is there a command to",
    "is there a way to",
    "is it possible to",
    "show me how to",
    "tell me how to",
    "teach me how to",
    "i would like to",
    "id like to",
    "i want to",
    "i need to",
    "i wanna",
    "i have to",
    "how do i",
    "how can i",
    "how would i",
    "how should i",
    "how do you",
    "how to",
    "can you",
    "could you",
    "would you",
    "will you",
    "help me",
    "give me a command to",
    "a command to",
    "command to",
    "command for",
    "a command that",
    "in the terminal",
    "in terminal",
    "from the terminal",
    "using the terminal",
    "from the command line",
    "on the command line",
    "in bash",
    "in zsh",
    "on linux",
    "on ubuntu",
    "on debian",
    "on my mac",
    "on mac",
    "on macos",
    "for me",
    "real quick",
    "quickly",
    "thanks",
    "thank you",
    "please",
    "pls",
    "plz",
    "just",
    "kindly",
    "go ahead and",
];

/// Filler phrases by first word, longest first.
pub fn fillers() -> &'static HashMap<&'static str, Vec<Vec<&'static str>>> {
    static F: OnceLock<HashMap<&'static str, Vec<Vec<&'static str>>>> = OnceLock::new();
    F.get_or_init(|| {
        let mut m: HashMap<&str, Vec<Vec<&str>>> = HashMap::new();
        for f in FILLERS {
            let words: Vec<&str> = f.split(' ').collect();
            m.entry(words[0]).or_default().push(words);
        }
        for v in m.values_mut() {
            v.sort_by_key(|f| std::cmp::Reverse(f.len()));
        }
        m
    })
}

pub fn stem(w: &str) -> String {
    const EXCEPT: &[(&str, &str)] = &[
        ("caches", "cache"),
        ("aliases", "alias"),
        ("ips", "ip"),
        ("cpus", "cpu"),
        ("gpus", "gpu"),
        ("its", "it"),
        ("this", "this"),
        ("does", "doe"),
        ("has", "has"),
        ("was", "was"),
        ("always", "always"),
        ("yes", "yes"),
        ("less", "less"),
        ("dns", "dns"),
        ("https", "https"),
        ("os", "os"),
        ("ps", "ps"),
        ("ls", "ls"),
        ("macos", "macos"),
        ("news", "news"),
        ("lens", "lens"),
        ("bytes", "byte"),
        ("kubernetes", "kubernetes"),
        ("windows", "windows"),
        ("series", "series"),
        ("species", "species"),
        ("analyses", "analysis"),
    ];
    if let Some((_, s)) = EXCEPT.iter().find(|(k, _)| *k == w) {
        return s.to_string();
    }
    let n = w.len();
    if n <= 3 || !w.bytes().all(|b| b.is_ascii_lowercase()) {
        return w.to_string();
    }
    if let Some(b) = w.strip_suffix("ies") {
        return format!("{b}y");
    }
    if w.ends_with("sses") {
        return w[..n - 2].to_string();
    }
    for suf in ["xes", "ches", "shes", "zes"] {
        if w.ends_with(suf) {
            return w[..n - 2].to_string();
        }
    }
    if w.ends_with('s')
        && !w.ends_with("ss")
        && !w.ends_with("us")
        && !w.ends_with("is")
        && !w.ends_with("as")
    {
        return w[..n - 1].to_string();
    }
    w.to_string()
}

pub fn synonym(w: &str) -> &str {
    match w {
        "directory" | "dir" | "directorie" | "folders" => "folder",
        "remove" | "erase" | "rm" => "delete",
        "biggest" => "largest",
        "bigger" => "larger",
        "big" | "huge" => "large",
        "tiny" => "small",
        // generic "display" verbs mean the same here; "show" is a soft word
        "display" | "view" | "list" | "print" => "show",
        "ram" | "mem" => "memory",
        "pc" | "machine" | "laptop" => "computer",
        "whats" => "what",
        "wifi" | "wi-fi" => "wifi",
        _ => w,
    }
}

/// Split into raw tokens, keeping quoted strings together.
pub fn raw_tokens(s: &str) -> Vec<(String, bool)> {
    let chars: Vec<char> = s
        .chars()
        .map(|c| match c {
            '\u{2019}' | '\u{2018}' => '\'',
            '\u{201c}' | '\u{201d}' => '"',
            c => c,
        })
        .collect();
    let mut out = Vec::new();
    let mut i = 0;
    while i < chars.len() {
        let c = chars[i];
        if c.is_whitespace() {
            i += 1;
            continue;
        }
        if c == '"' || c == '\'' || c == '`' {
            // A quote at a word start: find the closing quote followed by space/punct/end.
            let mut j = i + 1;
            let mut close = None;
            while j < chars.len() {
                if chars[j] == c && (j + 1 == chars.len() || !chars[j + 1].is_alphanumeric()) {
                    close = Some(j);
                    break;
                }
                j += 1;
            }
            if let Some(j) = close {
                let inner: String = chars[i + 1..j].iter().collect();
                if !inner.trim().is_empty() {
                    out.push((inner.trim().to_string(), true));
                }
                i = j + 1;
                continue;
            }
        }
        let mut j = i;
        while j < chars.len() && !chars[j].is_whitespace() {
            j += 1;
        }
        out.push((chars[i..j].iter().collect(), false));
        i = j;
    }
    out
}

pub fn strip_wrapping(t: &str) -> &str {
    let mut t = t.trim_start_matches(['(', '[', '"', '\'', '`', '<']);
    loop {
        let before = t.len();
        t = t.trim_end_matches([')', ']', '"', '\'', '`', '?', '!', ',', ';', '>']);
        // A trailing ':' or '.' after a letter/digit is sentence punctuation; ".." / "~/." stay.
        for p in ['.', ':'] {
            if t.len() > 1 && t.ends_with(p) {
                let prev = t[..t.len() - 1].chars().last().unwrap();
                if prev.is_alphanumeric() {
                    t = &t[..t.len() - 1];
                }
            }
        }
        if t.len() == before {
            return t;
        }
    }
}

/// `pre{name}suf` with one slot and plain path-ish affixes.
pub fn affixed_slot(t: &str) -> Option<(&str, &str, &str)> {
    let open = t.find('{')?;
    let close = open + t[open..].find('}')?;
    let (pre, suf) = (&t[..open], &t[close + 1..]);
    let name = &t[open + 1..close];
    let plain = |x: &str| {
        x.chars()
            .all(|c| c.is_ascii_alphanumeric() || "._/~:@+=-".contains(c))
    };
    let ok = !name.is_empty()
        && name.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
        && plain(pre)
        && plain(suf)
        && (!pre.is_empty() || !suf.is_empty());
    ok.then_some((pre, name, suf))
}

pub fn is_slot_token(t: &str) -> Option<&str> {
    let inner = t.strip_prefix('{')?.strip_suffix('}')?;
    let inner = inner
        .strip_prefix('{')
        .and_then(|x| x.strip_suffix('}'))
        .unwrap_or(inner);
    (!inner.is_empty()
        && inner
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_'))
    .then_some(inner)
}

/// Normalised request: tokens (fillers removed, words stemmed) and whether it has a negation.
#[derive(Debug, Clone)]
pub struct Norm {
    pub toks: Vec<Tok>,
    pub negated: bool,
}

/// `slots` is Some for phrasings (slot name -> kind); `{name}` tokens become slots.
/// Returns None for a phrasing with an unknown or embedded slot.
pub fn normalize_with(s: &str, slots: Option<&HashMap<String, Kind>>) -> Option<Norm> {
    let is_phrasing = slots.is_some();
    let mut toks: Vec<Tok> = Vec::new();
    for (raw, quoted) in raw_tokens(s) {
        if let Some(slots) = slots {
            if let Some(name) = is_slot_token(strip_wrapping(&raw)) {
                let kind = *slots.get(name)?;
                let class = match kind {
                    Kind::Num => Class::Num,
                    Kind::Arg => Class::Arg,
                    Kind::Word | Kind::Any => Class::Word,
                };
                toks.push(Tok {
                    norm: Cow::Borrowed(kind.placeholder()),
                    raw: String::new(),
                    class,
                    slot: Some((Cow::Owned(name.to_string()), kind)),
                    plural: false,
                    affix: None,
                    cut: false,
                });
                continue;
            }
            if let Some((pre, name, suf)) = affixed_slot(strip_wrapping(&raw))
                && let Some(&kind) = slots.get(name)
            {
                let argish = |x: &str| x.contains(['.', '/', '~', '@', ':']);
                let class = if argish(pre) || argish(suf) {
                    Class::Arg
                } else {
                    Class::Word
                };
                toks.push(Tok {
                    norm: Cow::Owned(format!("{pre}{}{suf}", kind.placeholder()).to_lowercase()),
                    raw: String::new(),
                    class,
                    slot: Some((Cow::Owned(name.to_string()), kind)),
                    plural: false,
                    affix: Some((
                        Cow::Owned(pre.to_lowercase()),
                        Cow::Owned(suf.to_lowercase()),
                    )),
                    cut: false,
                });
                continue;
            }
            if raw.contains('{')
                && raw.contains('}')
                && raw.chars().any(|c| c.is_ascii_alphabetic())
            {
                // a slot we cannot use (two in one token, odd characters): drop the phrasing
                let inner_slot = raw
                    .split('{')
                    .skip(1)
                    .filter_map(|p| p.split('}').next())
                    .any(|n| slots.contains_key(n));
                if inner_slot {
                    return None;
                }
            }
        }
        let t = if quoted {
            raw.as_str()
        } else {
            strip_wrapping(&raw)
        };
        if t.is_empty() {
            continue;
        }
        // "replace foo with https:" - a stripped ':' may belong to the value: never use it as one.
        let cut = !is_phrasing
            && !quoted
            && raw.len() > t.len()
            && raw[raw.find(t).unwrap_or(0) + t.len()..].contains(':');
        if t.bytes().all(|b| b.is_ascii_digit()) {
            toks.push(Tok {
                norm: Cow::Owned(t.to_string()),
                raw: t.into(),
                class: Class::Num,
                slot: None,
                plural: false,
                affix: None,
                cut,
            });
            continue;
        }
        let argish = quoted
            || t.starts_with('-')
            || t.contains([
                '.', '/', '~', '@', ':', '*', '$', '=', '\\', '|', '>', '<', '&', ';',
            ]);
        if argish {
            toks.push(Tok {
                norm: Cow::Owned(t.to_lowercase()),
                raw: t.into(),
                class: Class::Arg,
                slot: None,
                plural: false,
                affix: None,
                cut,
            });
            continue;
        }
        let mut cleaned = String::with_capacity(t.len());
        for c in t.chars().flat_map(char::to_lowercase) {
            if c.is_alphanumeric() || matches!(c, '+' | '#' | '-' | '_') {
                cleaned.push(c);
            }
        }
        let cleaned = if cleaned.starts_with('-') || cleaned.ends_with('-') {
            cleaned.trim_matches('-').to_string()
        } else {
            cleaned
        };
        if cleaned.is_empty() {
            continue;
        }
        // Phrasings never fill slots: skip the copy of the raw text.
        let raw = if is_phrasing {
            String::new()
        } else {
            t.to_string()
        };
        toks.push(Tok {
            norm: Cow::Owned(cleaned),
            raw,
            class: Class::Word,
            slot: None,
            plural: false,
            affix: None,
            cut,
        });
    }

    // Filler phrases.
    let mut drop = vec![false; toks.len()];
    let mut i = 0;
    'outer: while i < toks.len() {
        let cands = if toks[i].class == Class::Word {
            fillers().get(toks[i].norm.as_ref())
        } else {
            None
        };
        for f in cands.into_iter().flatten() {
            if i + f.len() <= toks.len()
                && f.iter().enumerate().all(|(k, w)| {
                    toks[i + k].class == Class::Word
                        && toks[i + k].slot.is_none()
                        && toks[i + k].norm == *w
                })
            {
                drop[i..i + f.len()].iter_mut().for_each(|d| *d = true);
                i += f.len();
                continue 'outer;
            }
        }
        i += 1;
    }
    let out = toks
        .into_iter()
        .zip(drop)
        .filter(|(_, d)| !d)
        .map(|(t, _)| t);

    // Negations, "ip address" -> "ip", stemming, synonyms.
    let mut negated = false;
    let mut res: Vec<Tok> = Vec::new();
    for t in out {
        if t.class != Class::Word || t.slot.is_some() {
            res.push(t);
            continue;
        }
        if is_negation(&t.norm) {
            negated = true;
        }
        let st = stem(&t.norm);
        let plural = st != t.norm && t.norm.ends_with('s');
        let syn = synonym(&st);
        let norm = if syn == t.norm {
            t.norm.clone()
        } else {
            Cow::Owned(syn.to_string())
        };
        if (norm == "address" || norm == "addres") && res.last().is_some_and(|p| p.norm == "ip") {
            continue;
        }
        res.push(Tok { norm, plural, ..t });
    }
    Some(Norm { toks: res, negated })
}

// ---------------------------------------------------------------- pre-tokenised form
//
// build.rs writes the embedded table in this line format (fields escaped with \\ \t \n):
//   O <os>
//   E <id> <command> <safety> <explanation> <slot=kind;slot=kind>
//   P <negated 0|1> <tok>\x1f<tok>...      tok = norm\x1eclass(W|N|A)\x1eslot name\x1ekind(n|a|w|y|-)\x1eplural(0|1)
//                                         \x1eaffix(0|1)\x1eprefix\x1esuffix
// Kinds keep their full spec in the E line (e.g. "arg:zip"); the token only needs the kind letter.

pub fn escape(s: &str) -> String {
    s.replace('\\', "\\\\")
        .replace('\t', "\\t")
        .replace('\n', "\\n")
}

pub fn unescape(s: &'static str) -> Cow<'static, str> {
    if !s.contains('\\') {
        return Cow::Borrowed(s);
    }
    let mut out = String::with_capacity(s.len());
    let mut it = s.chars();
    while let Some(c) = it.next() {
        if c == '\\' {
            match it.next() {
                Some('t') => out.push('\t'),
                Some('n') => out.push('\n'),
                Some(o) => out.push(o),
                None => {}
            }
        } else {
            out.push(c);
        }
    }
    Cow::Owned(out)
}

fn kind_char(k: Kind) -> char {
    match k {
        Kind::Num => 'n',
        Kind::Arg => 'a',
        Kind::Word => 'w',
        Kind::Any => 'y',
    }
}

pub fn encode_norm(n: &Norm) -> String {
    let clean = |s: &str| s.replace(['\x1e', '\x1f', '\t', '\n'], " ");
    let toks: Vec<String> = n
        .toks
        .iter()
        .map(|t| {
            let class = match t.class {
                Class::Word => 'W',
                Class::Num => 'N',
                Class::Arg => 'A',
            };
            let (name, kind) = match &t.slot {
                Some((name, k)) => (clean(name), kind_char(*k)),
                None => (String::new(), '-'),
            };
            let (pre, suf) = t
                .affix
                .as_ref()
                .map(|(p, s)| (clean(p), clean(s)))
                .unwrap_or_default();
            let has = t.affix.is_some() as u8;
            format!(
                "{}\x1e{class}\x1e{name}\x1e{kind}\x1e{}\x1e{has}\x1e{pre}\x1e{suf}",
                clean(&t.norm),
                t.plural as u8
            )
        })
        .collect();
    format!("{}\t{}", n.negated as u8, toks.join("\x1f"))
}

pub fn decode_norm(line: &'static str) -> Option<Norm> {
    let (neg, rest) = line.split_once('\t')?;
    let mut toks = Vec::new();
    for t in rest.split('\x1f').filter(|t| !t.is_empty()) {
        let mut f = t.split('\x1e');
        let norm = f.next()?;
        let class = match f.next()? {
            "W" => Class::Word,
            "N" => Class::Num,
            _ => Class::Arg,
        };
        let name = f.next()?;
        let kind = match f.next()? {
            "n" => Some(Kind::Num),
            "a" => Some(Kind::Arg),
            "w" => Some(Kind::Word),
            "y" => Some(Kind::Any),
            _ => None,
        };
        let plural = f.next()? == "1";
        let has_affix = f.next()? == "1";
        let (pre, suf) = (f.next()?, f.next()?);
        toks.push(Tok {
            norm: Cow::Borrowed(norm),
            raw: String::new(),
            class,
            slot: kind.map(|k| (Cow::Borrowed(name), k)),
            plural,
            affix: has_affix.then_some((Cow::Borrowed(pre), Cow::Borrowed(suf))),
            cut: false,
        });
    }
    Some(Norm {
        toks,
        negated: neg == "1",
    })
}

/// O(1) membership tests for the word lists (they are checked for every token of every phrasing).
pub fn is_soft_word(w: &str) -> bool {
    static S: OnceLock<HashSet<&'static str>> = OnceLock::new();
    S.get_or_init(|| SOFT.iter().copied().collect()).contains(w)
}
pub fn is_critical(w: &str) -> bool {
    static S: OnceLock<HashSet<&'static str>> = OnceLock::new();
    S.get_or_init(|| CRITICAL.iter().copied().collect())
        .contains(w)
}
pub fn is_negation(w: &str) -> bool {
    static S: OnceLock<HashSet<&'static str>> = OnceLock::new();
    S.get_or_init(|| NEGATIONS.iter().copied().collect())
        .contains(w)
}
pub fn is_blocked_value(w: &str) -> bool {
    static S: OnceLock<HashSet<&'static str>> = OnceLock::new();
    S.get_or_init(|| BLOCKED_VALUES.iter().copied().collect())
        .contains(w)
}

// ---------------------------------------------------------------- compiling the table
//
// The whole index is computed here, at compile time for the embedded table (build.rs) and at
// load time for $SHELP_LOOKUP_FILE, so that loading costs only line slicing and map inserts.
// Line format (fields separated by \t; E fields escaped with escape()):
//   O <os>
//   E <id> <command> <safety> <explanation> <slot=kind;slot=kind>
//   P <flags> <content words> <exact key> <word-set key> <soft words> <negated> <tokens>
//       flags: s = has slots, w = has a name slot, c = class-fillable (see analyze)
//   D <content key> <number of entries using it>          (after the entries of an OS)

/// One lookup.json entry.
pub struct EntrySpec {
    pub id: String,
    pub command: String,
    pub safety: String,
    pub explanation: String,
    /// (slot, kind spec such as "num" or "arg:zip"), sorted
    pub slots: Vec<(String, String)>,
    pub phrasings: Vec<String>,
}

pub fn content(toks: &[Tok]) -> Vec<&Tok> {
    toks.iter().filter(|t| !t.is_soft()).collect()
}

pub fn joined(toks: &[&Tok], placeholders: bool) -> String {
    toks.iter()
        .map(|t| t.key(placeholders))
        .collect::<Vec<_>>()
        .join(" ")
}

pub fn set_key(toks: &[&Tok], placeholders: bool) -> String {
    let mut v: Vec<&str> = toks.iter().map(|t| t.key(placeholders)).collect();
    v.sort_unstable();
    v.dedup();
    v.join(" ")
}

/// slot -> kind, or None if a kind is unknown (the entry is skipped).
pub fn slot_kinds(slots: &[(String, String)]) -> Option<HashMap<String, Kind>> {
    slots
        .iter()
        .map(|(k, v)| Some((k.clone(), Kind::parse(v.split(':').next().unwrap_or(""))?)))
        .collect()
}

pub struct Info {
    pub has_slots: bool,
    pub has_word_slot: bool,
    /// At most one num and one arg slot, no name slot, no literal num/arg, no affix:
    /// values can be assigned by token class, so the phrasing joins the exact/word-set template maps.
    pub class_fillable: bool,
}

/// Is this normalised phrasing usable, and how? `needed` = slots the command uses.
pub fn analyze(n: &Norm, kinds: &HashMap<String, Kind>, needed: &[&str]) -> Option<Info> {
    if n.toks.is_empty() {
        return None;
    }
    let slots: Vec<&(Cow<'static, str>, Kind)> =
        n.toks.iter().filter_map(|t| t.slot.as_ref()).collect();
    if slots
        .iter()
        .any(|(name, _)| !kinds.contains_key(name.as_ref()))
    {
        return None;
    }
    // Every slot the command uses must appear in the phrasing.
    if needed.iter().any(|k| !slots.iter().any(|(n, _)| n == k)) {
        return None;
    }
    let has_slots = !slots.is_empty();
    let has_word_slot = slots
        .iter()
        .any(|(_, k)| matches!(k, Kind::Word | Kind::Any));
    let literal_args = n
        .toks
        .iter()
        .any(|t| t.slot.is_none() && t.class != Class::Word);
    let affixed = n.toks.iter().any(|t| t.affix.is_some());
    let num_slots = slots.iter().filter(|(_, k)| *k == Kind::Num).count();
    let arg_slots = slots.iter().filter(|(_, k)| *k == Kind::Arg).count();
    let class_fillable =
        !has_word_slot && !literal_args && !affixed && num_slots <= 1 && arg_slots <= 1;
    // A template needs a literal anchor; a name slot needs a strong one
    // ("install {pkg}" yes, "add {pkg}" / "get me {pkg}" no).
    let anchors: Vec<&Tok> = n
        .toks
        .iter()
        .filter(|t| !t.is_soft() && t.slot.is_none())
        .collect();
    if has_slots && anchors.is_empty() {
        return None;
    }
    if has_word_slot
        && anchors
            .iter()
            .all(|t| WEAK_ANCHORS.contains(&t.norm.as_ref()))
    {
        return None;
    }
    Some(Info {
        has_slots,
        has_word_slot,
        class_fillable,
    })
}

// Sections of one OS in the compiled table, in file order (E, P, XL, XT, SL, ST, OT, IV, D).
pub const SEC_E: usize = 0;
pub const SEC_P: usize = 1;
/// exact phrase, no slots: joined keys -> phrasings
pub const SEC_XL: usize = 2;
/// exact phrase, class-fillable template
pub const SEC_XT: usize = 3;
/// same content words, no slots: sorted unique keys -> phrasings
pub const SEC_SL: usize = 4;
/// same content words, class-fillable template
pub const SEC_ST: usize = 5;
/// ordered templates: "<content len> <anchor word>" -> phrasings
pub const SEC_OT: usize = 6;
/// fuzzy inverted index: content key -> phrasings
pub const SEC_IV: usize = 7;
/// content key -> number of entries using it
pub const SEC_D: usize = 8;

/// Smallest literal word among a template's content tokens ("" if none): a request can only
/// fill the template ordered if it has this word too.
pub fn anchor<'a>(cont: &[&'a Tok]) -> &'a str {
    cont.iter()
        .filter(|t| t.slot.is_none() && t.class == Class::Word)
        .map(|t| t.norm.as_ref())
        .min()
        .unwrap_or("")
}

/// Compile the table into the text the app searches in place (no index is built at runtime).
///
/// ```text
/// O \t os \t entries \t start of each section ... \t end     one header line per OS
/// #                                                         end of headers
/// <body>                                                    offsets are relative to here
/// ```
/// Sections (see `SEC_*`): `E` lines `id \t command \t safety \t explanation \t slot=kind;...`,
/// `P` lines `entry offset \t flags \t content len \t soft words \t negated \t tokens`, then
/// index sections of `key \t value` lines sorted by key (binary searched): phrasing offsets
/// (comma separated) or, in `D`, a count. Offsets of E/P lines are relative to their section.
pub fn compile(oses: &[(String, Vec<EntrySpec>)]) -> String {
    use std::collections::BTreeMap;
    let mut headers = String::new();
    let mut body = String::new();
    for (os, entries) in oses {
        let mut sec_e = String::new();
        let mut sec_p = String::new();
        let mut idx: Vec<BTreeMap<String, Vec<usize>>> = vec![BTreeMap::new(); 6];
        let mut add = |m: usize, key: String, poff: usize| {
            let v = idx[m - SEC_XL].entry(escape(&key)).or_default();
            if v.last() != Some(&poff) {
                v.push(poff);
            }
        };
        // content key -> (last entry seen, entries using it)
        let mut df: HashMap<String, (usize, usize)> = HashMap::new();
        let mut n = 0;
        for e in entries {
            let Some(kinds) = slot_kinds(&e.slots) else {
                continue;
            };
            let needed: Vec<&str> = kinds
                .keys()
                .filter(|k| e.command.contains(&format!("{{{k}}}")))
                .map(|k| k.as_str())
                .collect();
            let slot_txt: Vec<String> = e.slots.iter().map(|(k, v)| format!("{k}={v}")).collect();
            let eoff = sec_e.len();
            sec_e.push_str(&format!(
                "{}\t{}\t{}\t{}\t{}\n",
                escape(&e.id),
                escape(&e.command),
                escape(&e.safety),
                escape(&e.explanation),
                escape(&slot_txt.join(";"))
            ));
            let mut seen: HashSet<String> = HashSet::new();
            for p in &e.phrasings {
                let Some(nm) = normalize_with(p, Some(&kinds)) else {
                    continue;
                };
                let Some(info) = analyze(&nm, &kinds, &needed) else {
                    continue;
                };
                let enc = encode_norm(&nm);
                if !seen.insert(enc.clone()) {
                    continue; // same normalised phrasing ("... please", "... on linux")
                }
                let all: Vec<&Tok> = nm.toks.iter().collect();
                let cont = content(&nm.toks);
                let soft: Vec<&str> = nm
                    .toks
                    .iter()
                    .filter(|t| t.is_soft())
                    .map(|t| t.norm.as_ref())
                    .collect();
                let mut flags = String::new();
                for (on, c) in [
                    (info.has_slots, 's'),
                    (info.has_word_slot, 'w'),
                    (info.class_fillable, 'c'),
                ] {
                    if on {
                        flags.push(c);
                    }
                }
                let poff = sec_p.len();
                sec_p.push_str(&format!(
                    "{eoff}\t{flags}\t{}\t{}\t{enc}\n",
                    cont.len(),
                    escape(&soft.join(" "))
                ));
                if !info.has_slots {
                    add(SEC_XL, joined(&all, false), poff);
                    if !cont.is_empty() {
                        add(SEC_SL, set_key(&cont, false), poff);
                    }
                } else {
                    add(SEC_OT, format!("{} {}", cont.len(), anchor(&cont)), poff);
                    if info.class_fillable {
                        add(SEC_XT, joined(&all, true), poff);
                        add(SEC_ST, set_key(&cont, true), poff);
                    }
                }
                if !(info.has_word_slot || info.has_slots && !info.class_fillable) {
                    for t in &cont {
                        add(SEC_IV, t.key(false).to_string(), poff);
                    }
                }
                for t in &cont {
                    let d = df
                        .entry(t.key(false).to_string())
                        .or_insert((usize::MAX, 0));
                    if d.0 != n {
                        *d = (n, d.1 + 1);
                    }
                }
            }
            n += 1;
        }
        let mut starts = Vec::new();
        starts.push(body.len());
        body.push_str(&sec_e);
        starts.push(body.len());
        body.push_str(&sec_p);
        for m in idx {
            starts.push(body.len());
            for (k, v) in m {
                let v: Vec<String> = v.iter().map(|o| o.to_string()).collect();
                body.push_str(&format!("{k}\t{}\n", v.join(",")));
            }
        }
        starts.push(body.len());
        let d: std::collections::BTreeMap<String, usize> =
            df.into_iter().map(|(k, (_, c))| (escape(&k), c)).collect();
        for (k, c) in d {
            body.push_str(&format!("{k}\t{c}\n"));
        }
        starts.push(body.len());
        let starts: Vec<String> = starts.iter().map(|s| s.to_string()).collect();
        headers.push_str(&format!("O\t{os}\t{n}\t{}\n", starts.join("\t")));
    }
    headers + "#\n" + &body
}
