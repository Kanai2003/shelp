//! File sizes: makes `find -size` in a model answer carry the size the request names.
//!
//! The small models repeat sizes they saw often in training ("bigger than 1gb" -> `+100M`), write
//! ones that find rejects (`+1.5G`) or drop the size. The request says it plainly, so the size is
//! read from there. Where the request has more than one reading (two sizes, "except files over
//! 1gb"), the command stays as it is and the answer gets a warning when the two disagree.

use fancy_regex::Regex as Fancy;
use regex::Regex;
use std::sync::OnceLock;

#[derive(Debug, Clone, Copy, PartialEq)]
enum Dir {
    Over,
    Under,
    Exact,
    /// "100mb files": keep the sign the command has.
    Unknown,
}

#[derive(Debug, Clone, PartialEq)]
struct Size {
    bytes: u64,
    start: usize,
    end: usize,
    /// "100m", "10k": could be something else than a size.
    vague: bool,
}

#[derive(Debug, Clone, PartialEq)]
enum Goal {
    None,
    One(u64, Dir),
    Range(u64, u64),
    /// Sizes are named, but what they apply to is not certain.
    Unsure(Vec<u64>),
}

const K: u64 = 1 << 10;
const M: u64 = 1 << 20;
const G: u64 = 1 << 30;
const T: u64 = 1 << 40;

const NUMBER: &str = r"(?:\d{1,3}(?:,\d{3})+(?!\d)|\d+(?:[.,]\d+)?|\.\d+)(?:\s+and\s+a\s+half|\s+(?:thousand|million|billion))?|WORD(?:[\s-]+(?:and\s+)?WORD)*";
const WORD: &str = r"(?:an?|half|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion)";
const UNIT: &str = r"bytes?|kb|kib|kilobytes?|kibibytes?|k|mb|mib|megs?|megabytes?|mebibytes?|m|gb|gib|gigs?|gigabytes?|gibibytes?|g|tb|tib|terabytes?|tebibytes?|t";

/// [`NUMBER`] with the number words filled in.
fn number_re() -> String {
    NUMBER.replace("WORD", WORD)
}

/// "1,000", "1,5", "1.5 million", "half a", "two hundred and fifty", "one and a half"
fn number(s: &str) -> Option<f64> {
    let words: Vec<&str> = s
        .split(|c: char| c.is_whitespace() || c == '-')
        .filter(|w| !w.is_empty() && *w != "and")
        .collect();
    let (mut total, mut part) = (0.0, 0.0);
    for (i, w) in words.iter().enumerate() {
        let many = f64::max(part, if part > 0.0 { 0.0 } else { 1.0 });
        match *w {
            // "half a", "one and a half"
            "a" | "an" if words.contains(&"half") => {}
            "a" | "an" if i == 0 => part = 1.0,
            "half" => part += 0.5,
            "hundred" => part = many * 100.0,
            "thousand" => (total, part) = (total + many * 1e3, 0.0),
            "million" => (total, part) = (total + many * 1e6, 0.0),
            "billion" => (total, part) = (total + many * 1e9, 0.0),
            w if w.starts_with(|c: char| c.is_ascii_digit() || c == '.') => {
                let thousands = w.split(',').skip(1).all(|g| g.len() == 3) && !w.contains('.');
                part = w
                    .replace(',', if thousands { "" } else { "." })
                    .parse()
                    .ok()?;
            }
            w => {
                const SMALL: [&str; 12] = [
                    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
                    "eleven", "twelve",
                ];
                const TENS: [&str; 8] = [
                    "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
                ];
                part += if let Some(n) = SMALL.iter().position(|x| *x == w) {
                    n as f64 + 1.0
                } else if let Some(n) = TENS.iter().position(|x| *x == w) {
                    n as f64 * 10.0 + 20.0
                } else if w == "fifteen" {
                    15.0
                } else {
                    return None;
                };
            }
        }
    }
    Some(total + part)
}

fn unit(s: &str) -> Option<u64> {
    Some(match s.as_bytes().first()? {
        b'b' => 1,
        b'k' => K,
        b'm' => M,
        b'g' => G,
        b't' => T,
        _ => return None,
    })
}

fn bytes(n: f64, unit: u64) -> Option<u64> {
    let b = n * unit as f64;
    (b >= 1.0 && b < (1u64 << 53) as f64).then_some(b as u64)
}

/// Every file size named in `text` (lower case), in order.
fn sizes(text: &str) -> Vec<Size> {
    static RE: OnceLock<Fancy> = OnceLock::new();
    // Not part of a name: `backup-10gb`, `10gb.zip`, `/mnt/1tb/`.
    let re = RE.get_or_init(|| {
        let number = number_re();
        Fancy::new(&format!(
            r"(?:^|(?<=[\s(<>=+~≥≤])|(?<=\d[kmgt]-)|(?<=\d[kmgt]b-))({number})\s*({UNIT})(?![\w/]|\.\w|-(?!\d))"
        ))
        .expect("size pattern")
    });
    static OTHER: OnceLock<Regex> = OnceLock::new();
    let other = OTHER.get_or_init(|| {
        Regex::new(r"^\s*(lines?|rows?|words?|characters?|chars?|records?|entries|items|times|users?|requests?|tokens?|steps|minutes?|mins?|months?|meters?|people|downloads|views|old|ago|long|wide|videos?|resolution|deep)\b")
            .expect("noun pattern")
    });
    let mut out = Vec::new();
    for c in re.captures_iter(text).flatten() {
        let (all, n, u) = (c.get(0).unwrap(), c[1].to_string(), c[2].to_string());
        let letter = u.len() == 1;
        let word = !n.starts_with(|c: char| c.is_ascii_digit() || c == '.');
        if letter && (word || other.is_match(&text[all.end()..])) {
            continue; // "a t", "10k lines"
        }
        if let Some(bytes) = number(&n).and_then(|n| bytes(n, unit(&u)?)) {
            out.push(Size {
                bytes,
                start: all.start(),
                end: all.end(),
                vague: letter,
            });
        }
    }
    out
}

const THAN: &str = r"\s+(?:in\s+size\s+)?th[ae]n";
const MORE: &str = r"(?:more|bigg?er|larger|greater|heavier|higher)";
const LESS: &str = r"(?:less|smaller|lower|lighter|fewer|tinier)";

/// What the words around a size say about it.
fn direction(before: &str, after: &str) -> Dir {
    static RES: OnceLock<[Regex; 7]> = OnceLock::new();
    const TAIL: &str = r"\s*(?:(?:about|around|size|of)\s+)*$";
    let [no_more, no_less, over, under, exact, or_more, or_less] = RES.get_or_init(|| {
        let not = r"\b(?:no|not|isn'?t|aren'?t)\s+";
        [
            format!(r"{not}(?:{MORE}{THAN}|over|above){TAIL}"),
            format!(r"{not}(?:{LESS}{THAN}|under|below){TAIL}"),
            format!(r"(?:>=?(?:\s*th[ae]n)?|≥|\bover|\babove|\bbeyond|\bpast|\bexceed(?:s|ing)?|\b{MORE}{THAN}|\bat\s+least|\bmin(?:imum)?){TAIL}"),
            format!(r"(?:<=?(?:\s*th[ae]n)?|≤|\bunder|\bbelow|\bup\s+to|\b{LESS}{THAN}|\bat\s+most|\bmax(?:imum)?){TAIL}"),
            format!(r"\bexactly{TAIL}"),
            r"^\s*(?:\+|(?:or|and)\s+(?:more|bigg?er|larger|greater|over|above|up|heavier)\b)".to_string(),
            r"^\s*(?:or|and)\s+(?:less|smaller|under|below|lighter)\b".to_string(),
        ]
        .map(|p| Regex::new(&p).expect("direction pattern"))
    });
    if no_more.is_match(before) || or_less.is_match(after) {
        Dir::Under
    } else if no_less.is_match(before) || or_more.is_match(after) || over.is_match(before) {
        Dir::Over
    } else if under.is_match(before) {
        Dir::Under
    } else if exact.is_match(before) {
        Dir::Exact
    } else {
        Dir::Unknown
    }
}

/// "between 10mb and 1gb", "from 10 to 50 mb", "10mb-1gb".
fn range(text: &str) -> Option<(u64, u64)> {
    static RE: OnceLock<Fancy> = OnceLock::new();
    let re = RE.get_or_init(|| {
        let number = number_re();
        let a = format!(r"({number})\s*({UNIT})?");
        Fancy::new(&format!(
            r"(?:\bbetween\s+{a}\s+(?:and|to)\s+|\bfrom\s+{a}\s+(?:to|up\s+to)\s+|(?:^|\s){a}\s*[-–]\s*)({number})\s*({UNIT})(?![\w/-]|\.\w)"
        ))
        .expect("range pattern")
    });
    let c = re.captures(text).ok()??;
    let group = |i: usize| c.get(i).map(|m| m.as_str());
    let i = [1, 3, 5].into_iter().find(|&i| group(i).is_some())?;
    let high_unit = unit(group(8)?)?;
    let low_unit = group(i + 1).map_or(Some(high_unit), unit)?;
    let low = bytes(number(group(i)?)?, low_unit)?;
    let high = bytes(number(group(7)?)?, high_unit)?;
    (low < high).then_some((low, high))
}

/// "bigger than 100mb but smaller than 500mb", in either order. Only when nothing else stands
/// between the sizes: "images over 1mb and videos under 4gb" names two kinds of files.
fn both_sides(text: &str, found: &[Size]) -> Option<(u64, u64)> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| {
        let side = format!(r"(?:{MORE}|{LESS}){THAN}|over|above|under|below|at\s+least|at\s+most|up\s+to|[<>]=?");
        Regex::new(&format!(
            r"^\s*(?:in\s+size\s*)?,?\s*(?:(?:and|but|yet)\s+)?(?:(?:also|still|are|is|not|no)\s+)*(?:{side})\s*$"
        ))
        .expect("two sides pattern")
    });
    let [a, b] = found else { return None };
    let between = &text[a.end..b.start];
    if !re.is_match(between) {
        return None;
    }
    let sides = (
        direction(&text[..a.start], ""),
        direction(between, &text[b.end..]),
    );
    let (low, high) = match sides {
        (Dir::Over, Dir::Under) => (a.bytes, b.bytes),
        (Dir::Under, Dir::Over) => (b.bytes, a.bytes),
        _ => return None,
    };
    (low < high).then_some((low, high))
}

fn goal(request: &str) -> Goal {
    static EXCEPT: OnceLock<Regex> = OnceLock::new();
    let text = request.to_lowercase().replace('’', "'");
    let found = sizes(&text);
    let Some(first) = found.first() else {
        return Goal::None;
    };
    let unsure = || Goal::Unsure(found.iter().map(|s| s.bytes).collect());
    // "all files except those over 1gb", "don't show files under 1mb"
    let except = EXCEPT.get_or_init(|| {
        Regex::new(r"\b(except|exclud\w+|without|skip\w*|ignor\w+|don'?t|do not|never|but not|other than|apart from|unless|if|keep\w*)\b")
            .expect("exception pattern")
    });
    if except.is_match(&text[..first.start]) {
        return unsure();
    }
    if let Some((low, high)) = range(&text) {
        // Both ends, or only the last one ("between 10 and 50 mb"), and no other size.
        let ends = |s: &Size| s.bytes == low || s.bytes == high;
        return if found.len() <= 2 && found.iter().all(ends) {
            Goal::Range(low, high)
        } else {
            unsure()
        };
    }
    if found.len() > 1 {
        return match both_sides(&text, &found) {
            Some((low, high)) => Goal::Range(low, high),
            None => unsure(),
        };
    }
    let dir = direction(&text[..first.start], &text[first.end..]);
    if first.vague && dir == Dir::Unknown {
        return unsure();
    }
    Goal::One(first.bytes, dir)
}

/// 1 GB is written as 1G, 1024M or 1000M.
fn same(a: u64, b: u64) -> bool {
    a.abs_diff(b) as f64 <= a.max(b) as f64 * 0.03
}

/// "1 GB", "1.5 GB", "500 bytes"
fn pretty(b: u64) -> String {
    let (div, name) = match b {
        T.. => (T, "TB"),
        G.. => (G, "GB"),
        M.. => (M, "MB"),
        K.. => (K, "KB"),
        _ => return format!("{b} bytes"),
    };
    let n = (b as f64 / div as f64 * 100.0).round() / 100.0;
    format!("{n} {name}")
}

/// From this number of units on, what GNU find's rounding misses is under 1%.
const COARSE: u64 = 100;

/// `-size` with its value. find takes whole numbers only.
fn render(b: u64, sign: &str, os: &str) -> String {
    if sign.is_empty() {
        return format!("-size {b}c"); // `-size 1G` is "up to 1G" for GNU find
    }
    // BusyBox find knows no M and G, and counts in bytes: nothing is rounded.
    if os == "alpine" {
        return match b % K {
            0 => format!("-size {sign}{}k", b / K),
            _ => format!("-size {sign}{b}c"),
        };
    }
    let units = [(G, 'G', M, 'M'), (M, 'M', K, 'k'), (K, 'k', 1, 'c')];
    for (size, letter, below, small) in units {
        let n = b / size;
        if n == 0 || (b % size) * 1000 > b {
            continue;
        }
        // GNU find rounds file sizes up to the unit: `-size -1G` finds only empty files and
        // `-size -5M` none of 4 to 5 MB. A smaller unit makes up for that.
        if n < COARSE && sign == "-" && os != "macos" {
            return format!("-size -{}{small}", n * (size / below));
        }
        return format!("-size {sign}{n}{letter}");
    }
    format!("-size {sign}{b}c")
}

/// One `-size` in the command.
struct Slot {
    start: usize,
    end: usize,
    sign: String,
    /// None: find does not accept it.
    bytes: Option<u64>,
    /// `-size -5M` misses files, see [`render`].
    coarse: bool,
}

fn slots(command: &str, os: &str) -> Vec<Slot> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| {
        Regex::new(r#"-size\s+["']?([+-]?)([\d.,]*)([A-Za-z]*)["']?([^\s;|&()\\"']*)"#)
            .expect("slot pattern")
    });
    re.captures_iter(command)
        .map(|c| {
            let (mac, busybox) = (os == "macos", os == "alpine");
            let unit = match &c[3] {
                "" => Some(512),
                "b" if !mac => Some(512),
                "c" => Some(1),
                "w" if !mac => Some(2),
                "k" => Some(K),
                "M" if !busybox => Some(M),
                "G" if !busybox => Some(G),
                "T" if mac => Some(T),
                _ => None,
            };
            // `-20M*m`: find rejects it
            let n = c[2].parse::<u64>().ok().filter(|_| c[4].is_empty());
            let all = c.get(0).unwrap();
            Slot {
                start: all.start(),
                end: all.end(),
                sign: c[1].to_string(),
                bytes: n.zip(unit).and_then(|(n, u)| n.checked_mul(u)),
                coarse: !mac
                    && !busybox
                    && &c[1] == "-"
                    && n.is_some_and(|n| n < COARSE)
                    && unit > Some(1),
            }
        })
        .collect()
}

impl Slot {
    fn fits(&self, want: u64, dir: Dir) -> bool {
        let sign = match dir {
            Dir::Over => self.sign == "+",
            Dir::Under => self.sign == "-",
            Dir::Exact => self.sign.is_empty(),
            Dir::Unknown => true,
        };
        sign && !self.coarse && self.bytes.is_some_and(|b| same(b, want))
    }
}

/// Correct the command and its explanation in place, or say why the size needs a look.
pub fn correct(
    request: &str,
    os: &str,
    command: &mut String,
    explanation: &mut String,
) -> Option<String> {
    static FIND: OnceLock<Regex> = OnceLock::new();
    let find = FIND.get_or_init(|| Regex::new(r"(^|[\s;&|(/])find\s").expect("find pattern"));
    let finds = find.find_iter(command).count();
    if finds == 0 {
        return None;
    }
    let goal = goal(request);
    let slots = slots(command, os);
    // "4k videos", "less than 5 m old": a lone letter means a size only next to a `-size`.
    if slots.is_empty() && sizes(&request.to_lowercase()).iter().all(|s| s.vague) {
        return None;
    }
    let has = |words: &[&str]| words.iter().any(|w| command.contains(w));
    // Tests that are joined with "or" or turned around can't be edited one by one.
    let plain = finds == 1 && !has(&[" ! ", " -not ", " -o ", " -or ", "\\(", " , "]);

    let (new, old) = match &goal {
        // Only another way to write the same size: `+1G` is `+1048576k`.
        Goal::None if os == "alpine" && slots.iter().any(|s| s.bytes.is_none()) => {
            let (from, to) = (command.clone(), in_k(command));
            *command = to;
            let bad = self::slots(command, os)
                .into_iter()
                .find(|s| s.bytes.is_none());
            return bad.map(|_| {
                *command = from;
                "find may not accept this size".to_string()
            });
        }
        Goal::None => {
            let bad = slots.iter().find(|s| s.bytes.is_none())?;
            return Some(format!(
                "find may not accept `{}`",
                &command[bad.start..bad.end]
            ));
        }
        Goal::Unsure(sizes) => {
            let known = |s: &Slot| s.bytes.is_some_and(|b| sizes.iter().any(|&w| same(b, w)));
            if !slots.is_empty() && slots.iter().all(known) {
                return None;
            }
            let named: Vec<String> = sizes.iter().map(|&b| pretty(b)).collect();
            return Some(format!(
                "check the file size: you mentioned {}",
                named.join(" and ")
            ));
        }
        Goal::One(want, dir) => {
            if !slots.is_empty() && slots.iter().all(|s| s.fits(*want, *dir)) {
                return None;
            }
            let sign = |s: &str| match dir {
                Dir::Over => "+".to_string(),
                Dir::Under => "-".to_string(),
                Dir::Exact => String::new(),
                Dir::Unknown => s.to_string(),
            };
            match &slots[..] {
                [s] if plain => (
                    splice(command, s, &render(*want, &sign(&s.sign), os)),
                    Some(s),
                ),
                [] if plain && *dir != Dir::Unknown => {
                    (insert(command, &render(*want, &sign(""), os)), None)
                }
                _ => (None, None),
            }
        }
        Goal::Range(low, high) => {
            let (a, b) = (render(*low, "+", os), render(*high, "-", os));
            let (fits_low, fits_high) = (
                |s: &Slot| s.fits(*low, Dir::Over),
                |s: &Slot| s.fits(*high, Dir::Under),
            );
            match &slots[..] {
                [x, y] if (fits_low(x) && fits_high(y)) || (fits_high(x) && fits_low(y)) => {
                    return None;
                }
                [x, y] if plain => {
                    let done = splice(command, y, &b).unwrap_or_default();
                    (splice(&done, x, &a), None)
                }
                [s] if plain => (splice(command, s, &format!("{a} {b}")), None),
                [] if plain => (insert(command, &format!("{a} {b}")), None),
                _ => (None, None),
            }
        }
    };
    let Some(new) = new else {
        return Some(format!(
            "you asked for {}, and this command may not check that",
            describe(&goal)
        ));
    };
    *explanation = reword(explanation, &goal, old);
    *command = new;
    None
}

/// `-size +10M` and `-size -1G` in the largest unit BusyBox find has.
fn in_k(command: &str) -> String {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re =
        RE.get_or_init(|| Regex::new(r"(-size\s+[+-]?)(\d{1,9})([MG])\b").expect("unit pattern"));
    re.replace_all(command, |c: &regex::Captures| {
        let unit = if &c[3] == "G" { M } else { K };
        let n = c[2].parse::<u64>().expect("digits") * unit;
        format!("{}{n}k", &c[1])
    })
    .into_owned()
}

fn splice(command: &str, slot: &Slot, value: &str) -> Option<String> {
    Some(format!(
        "{}{value}{}",
        &command[..slot.start],
        &command[slot.end..]
    ))
}

/// Add a missing `-size` after `-type f`. One more test can only make find match fewer files.
fn insert(command: &str, value: &str) -> Option<String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r"\bfind\s[^|;&]*?\s-type\s+f\b").expect("type pattern"));
    let m = re.find(command)?;
    let acted = ["-delete", "-exec", "-ok", "-print", "-ls", "-fprint"];
    if acted.iter().any(|a| m.as_str().contains(a)) {
        return None;
    }
    Some(format!(
        "{} {value}{}",
        &command[..m.end()],
        &command[m.end()..]
    ))
}

fn describe(goal: &Goal) -> String {
    match goal {
        Goal::One(b, Dir::Over) => format!("files over {}", pretty(*b)),
        Goal::One(b, Dir::Under) => format!("files under {}", pretty(*b)),
        Goal::One(b, Dir::Exact) => format!("files of exactly {}", pretty(*b)),
        Goal::One(b, Dir::Unknown) => pretty(*b),
        Goal::Range(a, b) => format!("files between {} and {}", pretty(*a), pretty(*b)),
        Goal::None | Goal::Unsure(_) => String::new(),
    }
}

/// The explanation speaks of the size the model wrote: say the right one, keep the rest.
fn reword(explanation: &str, goal: &Goal, old: Option<&Slot>) -> String {
    static RE: OnceLock<Regex> = OnceLock::new();
    let before = RE.get_or_init(|| {
        Regex::new(r"(?i)\b(?:(?:larger|bigger|greater|smaller|more|less)\s+than|over|under|above|below|of)\s+(?:about\s+)?$")
            .expect("wording pattern")
    });
    let text = explanation.to_ascii_lowercase(); // same length
    if let [s] = &sizes(&text)[..] {
        let head = &explanation[..s.start];
        let tail = &explanation[s.end..];
        let phrase = before.find(head);
        let keeps_side = match (goal, old) {
            (Goal::One(_, Dir::Over), Some(old)) => old.sign == "+",
            (Goal::One(_, Dir::Under), Some(old)) => old.sign == "-",
            (Goal::One(_, Dir::Unknown), Some(_)) => true,
            _ => false,
        };
        // The model can say "over 1 KB" beside `-size -1k`.
        let other_side = phrase.is_some_and(|p| {
            let over = direction(&text[..p.end()], "") == Dir::Over;
            match goal {
                Goal::One(_, Dir::Over) => !over,
                Goal::One(_, Dir::Under) => over,
                _ => false,
            }
        });
        if let (Goal::One(want, _), true) = (goal, keeps_side && !other_side) {
            return format!("{head}{}{tail}", pretty(*want));
        }
        if let Some(p) = phrase {
            let is = describe(goal);
            let is = is.strip_prefix("files ").unwrap_or(&is);
            return format!("{}{is}{tail}", &head[..p.start()]);
        }
    }
    let rest = explanation.trim_end();
    let sep = if rest.is_empty() { "" } else { " " };
    format!("{rest}{sep}Matches only {}.", describe(goal))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn busybox_find_has_no_m_or_g() {
        let fixed = |request: &str, command: &str| {
            let (mut c, mut e) = (command.to_string(), String::new());
            let warning = correct(request, "alpine", &mut c, &mut e);
            assert_eq!(warning, None, "{c}");
            c
        };
        for (request, command, want) in [
            (
                "files bigger than 1gb",
                "find . -type f -size +1048576k",
                "find . -type f -size +1048576k",
            ),
            (
                "files bigger than 1gb",
                "find . -type f -size +100M",
                "find . -type f -size +1048576k",
            ),
            (
                "files smaller than 5mb",
                "find . -type f -size -5120k",
                "find . -type f -size -5120k",
            ),
            (
                "files over 1.5mb",
                "find . -type f",
                "find . -type f -size +1536k",
            ),
            (
                "find the big files",
                "find / -type f -size +100M",
                "find / -type f -size +102400k",
            ),
        ] {
            assert_eq!(fixed(request, command), want, "{request}");
        }
    }

    /// (command, warning) after the correction; the explanation is checked separately.
    fn fix(os: &str, request: &str, command: &str) -> (String, Option<String>) {
        let (mut c, mut e) = (command.to_string(), "Finds files.".to_string());
        let w = correct(request, os, &mut c, &mut e);
        (c, w)
    }

    #[track_caller]
    fn becomes(request: &str, command: &str, want: &str) {
        assert_eq!(
            fix("debian", request, command),
            (want.into(), None),
            "{request}"
        );
        // and the result is left alone
        assert_eq!(
            fix("debian", request, want),
            (want.into(), None),
            "{request}"
        );
    }

    #[track_caller]
    fn stays(request: &str, command: &str) {
        assert_eq!(
            fix("debian", request, command),
            (command.into(), None),
            "{request}"
        );
    }

    #[track_caller]
    fn warns(request: &str, command: &str) {
        let (c, w) = fix("debian", request, command);
        assert_eq!(c, command, "{request}");
        assert!(w.is_some(), "{request}");
    }

    #[test]
    fn wrong_number_or_unit() {
        const F: &str = "find . -type f -size +100M";
        for (request, value) in [
            ("find me files bigger than 1gb", "+1G"),
            ("find me files biger then 1GB", "+1G"),
            ("files over 10 gigabytes", "+10G"),
            ("files larger than 50 megs", "+50M"),
            ("files above 64kb", "+64k"),
            ("files bigger than 1tb", "+1024G"),
            ("files bigger than 1.5gb", "+1536M"),
            ("files bigger than 1,5 gb", "+1536M"),
            ("files bigger than 2.5 mb", "+2560k"),
            ("files bigger than 1.3gb", "+1331M"),
            ("files bigger than 0.5 gb", "+512M"),
            ("files bigger than .5 gb", "+512M"),
            ("files over two hundred megabytes", "+200M"),
            ("files over a hundred and fifty mb", "+150M"),
            ("files over twenty-five mb", "+25M"),
            ("files over one and a half gb", "+1536M"),
            ("files over 2 and a half gb", "+2560M"),
            ("files over a million bytes", "+976k"),
            ("files over 1.5 million bytes", "+1464k"),
            ("files over 2 gibibytes", "+2G"),
            ("files beyond 3gb", "+3G"),
            ("files > than 20 megs", "+20M"),
            ("files bigger than half a gigabyte", "+512M"),
            ("files bigger than a gigabyte", "+1G"),
            ("files bigger than two gb", "+2G"),
            ("files bigger than 2,000 mb", "+2000M"),
            ("files bigger than 500 bytes", "+500c"),
            ("files >200mb", "+200M"),
            ("files 700mb or larger", "+700M"),
            ("files 300mb+", "+300M"),
            ("at least 3 gb files", "+3G"),
            ("200mb files", "+200M"),
            ("find files over 5g", "+5G"),
            ("files not smaller than 2gb", "+2G"),
            ("files over 1gb excluding node_modules", "+1G"),
            ("files bigger than 1gb in backup-10gb", "+1G"),
            ("find 3 biggest files over 1gb from the last 30 days", "+1G"),
        ] {
            becomes(request, F, &F.replace("+100M", value));
        }
        // the rest of the command is kept
        becomes(
            "delete files smaller than 5kb",
            "find ~/x -type f -size -5M -delete",
            "find ~/x -type f -size -5120c -delete",
        );
        // values that find rejects
        becomes(
            "files over 1.5gb",
            "find . -size +1.5G",
            "find . -size +1536M",
        );
        becomes("files over 5gb", "find . -size +5GB", "find . -size +5G");
        becomes("files over 5gb", "find . -size '+5g'", "find . -size +5G");
        becomes(
            "files under 20mb",
            "find . -size -20M*m -exec du -h {} +",
            "find . -size -20480k -exec du -h {} +",
        );
    }

    #[test]
    fn smaller_than() {
        const F: &str = "find . -type f -size -10M";
        becomes("files smaller than 10kb", F, &F.replace("10M", "10240c"));
        becomes("files under 300 kb", F, &F.replace("10M", "300k"));
        becomes("files not bigger than 1.5gb", F, &F.replace("10M", "1536M"));
        becomes("files of 20mb or less", F, &F.replace("10M", "20480k"));
        // the wrong side
        becomes(
            "files smaller than 10mb",
            "find . -size +10M",
            "find . -size -10240k",
        );
        becomes(
            "files bigger than 10mb",
            "find . -size -10M",
            "find . -size +10M",
        );
        // GNU find rounds up: -1M matches only empty files, -5M none of 4 to 5 MB
        becomes(
            "files smaller than 5mb",
            "find . -size -5M",
            "find . -size -5120k",
        );
        becomes(
            "files smaller than 1mb",
            "find . -size -1M",
            "find . -size -1024k",
        );
        becomes(
            "files smaller than 1gb",
            "find . -size -1G",
            "find . -size -1024M",
        );
        becomes(
            "files smaller than 1kb",
            "find . -size -1k",
            "find . -size -1024c",
        );
        let mac = "find . -size -1M";
        assert_eq!(
            fix("macos", "files smaller than 1mb", mac),
            (mac.into(), None)
        );
        becomes(
            "files of exactly 1kb",
            "find . -size -1k",
            "find . -size 1024c",
        );
    }

    #[test]
    fn right_answers_stay() {
        stays("files bigger than 100MB", "find . -type f -size +100M");
        stays("files bigger than 1gb", "find . -size +1024M");
        stays("files bigger than 1gb", "find . -size +1000M");
        stays("files bigger than 1gb", "find . -size +2097152");
        stays("files smaller than 500mb", "find . -size -500M");
        stays("files smaller than 5mb", "find . -size -5120k");
        stays(
            "files between 10mb and 1gb",
            "find . -size +10M -size -1024M",
        );
        stays("find big files", "find . -size +100M");
        stays("files over 1gb", "du -ah . | sort -rh | head");
        stays("files changed in the last 5 minutes", "find . -mmin -5");
        stays("files older than 30 days", "find . -mtime +30");
        stays("files with more than 10k lines", "find . -size +10k");
        stays("find my 4k videos", "find . -name '*4k*'");
        stays("files less than 5 m old", "find . -type f -mmin -5");
        stays("files changed under 10 m ago", "find . -type f -size +1M");
        stays("find 10gb.zip", "find . -name 10gb.zip");
        stays(
            "find the folder backup-10gb",
            "find . -type d -name backup-10gb",
        );
        stays(
            "split big.zip into 200mb parts",
            "split -b 200m big.zip part-",
        );
    }

    #[test]
    fn missing_size() {
        becomes(
            "delete files older than 30 days and bigger than 1gb",
            "find . -type f -mtime +30 -delete",
            "find . -type f -size +1G -mtime +30 -delete",
        );
        warns("delete files over 1gb", "find . -name '*.log' -delete");
        warns("delete files over 1gb", "find . -delete -type f");
        warns("delete 100mb files", "find . -type f -delete");
    }

    #[test]
    fn ranges() {
        const WANT: &str = "find . -type f -size +10M -size -1024M";
        for c in [
            "find . -type f -size +10M",
            "find . -type f",
            "find . -type f -size +100M -size -100M",
        ] {
            becomes("files between 10mb and 1gb", c, WANT);
        }
        becomes(
            "files from 10 to 50 mb",
            "find . -size +10M",
            "find . -size +10M -size -51200k",
        );
        becomes(
            "files 10mb-50mb",
            "find . -size +10M",
            "find . -size +10M -size -51200k",
        );
        warns("files between 1gb and 10mb", "find . -size +100M");
        for r in [
            "files bigger than 10mb but smaller than 1gb",
            "files over 10mb and under 1gb",
            "files under 1gb and over 10mb",
            "files larger than 10mb, smaller than 1gb",
        ] {
            becomes(
                r,
                "find . -type f -size +10M -type f -size +1G",
                "find . -type f -size +10M -type f -size -1024M",
            );
        }
        warns("images over 1mb and videos under 4gb", "find . -size +100M");
        warns("files under 10mb or over 1gb", "find . -size +100M");
        warns("files over 1gb and under 10mb", "find . -size +100M");
    }

    #[test]
    fn unsure_only_warns() {
        warns("all files except those over 1gb", "find . -size +100M");
        warns("don't show files under 1mb", "find . -size -100M");
        warns("files over 1gb and images over 5mb", "find . -size +100M");
        warns("shrink videos over 2gb to 500mb", "find . -size +100M");
        warns("find 100m files", "find . -size +10M");
        warns("find 4k videos", "find . -size +4K");
        warns("files over 1gb", "find . -size +100M -size -500M");
        warns("files over 1gb", "find . -size +1G -size +g");
        warns("files over 1gb", "find . ! -size -100M");
        warns("files over 1gb", "find . -name a -o -size +100M");
        warns("files over 1gb", "find a -size +5M; find b -size +5M");
        stays("files over 1gb and images over 5mb", "find . -size +1G");
    }

    #[test]
    fn explanations() {
        let say = |request: &str, command: &str, text: &str| {
            let (mut c, mut e) = (command.to_string(), text.to_string());
            assert_eq!(correct(request, "debian", &mut c, &mut e), None);
            e
        };
        let bigger = "Finds files larger than 100 MB below the current folder.";
        assert_eq!(
            say("files bigger than 1gb", "find . -size +100M", bigger),
            "Finds files larger than 1 GB below the current folder."
        );
        assert_eq!(
            say("files smaller than 1.5gb", "find . -size +100M", bigger),
            "Finds files under 1.5 GB below the current folder."
        );
        assert_eq!(
            say("files between 10mb and 1gb", "find . -size +100M", bigger),
            "Finds files between 10 MB and 1 GB below the current folder."
        );
        assert_eq!(
            say(
                "files over 1gb older than 30 days",
                "find . -type f -mtime +30 -delete",
                "Deletes old files."
            ),
            "Deletes old files. Matches only files over 1 GB."
        );
        assert_eq!(
            say("files bigger than 100mb", "find . -size +100M", bigger),
            bigger
        );
        assert_eq!(
            say(
                "files smaller than 1kb",
                "find . -size -1k",
                "Finds files over 1 KB and lists them."
            ),
            "Finds files under 1 KB and lists them."
        );
    }
}
