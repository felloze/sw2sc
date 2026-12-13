//! A SolidWorks document's component tree, read from the file's own XML
//! (port of `parse_tree`, `_tag`, `_floats` and the `Tree` types in `sw2sc/model.py`).
//!
//! `swXmlContents/COMPINSTANCETREE` holds the whole nested tree of an assembly: the referenced
//! files, every (sub)assembly definition, and each placed instance with its 4x4 transform in
//! metres and its suppressed/hidden flags. The top-level file carries all of it, so a
//! subassembly's own file is only needed for its properties and feature tree.
//!
//! No XML crate is added: [`elements`] scans the text into a flat list of elements carrying their
//! depth, which is all `parse_tree` needs — it walks every element, plus the direct children of
//! each `swModel`. Where the two implementations could differ (entity unescaping, a namespace
//! prefix, markup the scanner cannot place) the scanner follows `xml.etree.ElementTree`, because
//! Python is the reference this port has to agree with. Unlike `ElementTree` it does not reject a
//! malformed document: it reads what it can, and the caller reports what is missing.

use std::collections::HashMap;

pub const TREE_STREAM: &str = "swXmlContents/COMPINSTANCETREE";

/// A placed instance inside an assembly definition.
#[derive(Debug, Clone, Default)]
pub struct Reference {
    pub id: String,
    pub name: String,
    pub number: i64,
    pub model_ref: String,
    pub configuration: String,
    pub suppressed: bool,
    pub hidden: bool,
    pub exclude_from_bom: bool,
    pub virtual_component: bool,
    /// The 16 numbers as stored (metres); empty unless the record held exactly 16.
    pub transform: Vec<f64>,
}

/// One (sub)assembly or part definition.
#[derive(Debug, Clone, Default)]
pub struct ModelDef {
    pub id: String,
    pub name: String,
    pub configuration: String,
    pub file_path: String,
    /// `PART` or `ASSEMBLY`
    pub doc_type: String,
    pub bbox: Vec<f64>,
    pub refs: Vec<Reference>,
}

/// The definitions and which one is the top of the assembly.
#[derive(Debug, Clone, Default)]
pub struct Tree {
    pub models: HashMap<String, ModelDef>,
    /// Document order of the model ids, so a port that walks the tree agrees with Python's dict.
    pub order: Vec<String>,
    pub root: String,
    /// The `swVersion` of the document element, as `model.load` reads it.
    pub sw_version: String,
}

impl Tree {
    pub fn get(&self, id: &str) -> Option<&ModelDef> {
        self.models.get(id)
    }

    /// Whether the tree defines this model at all: an instance pointing elsewhere is a broken
    /// reference, not a component.
    pub fn has(&self, id: &str) -> bool {
        self.models.contains_key(id)
    }
}

/// The document element's attribute, which is where `model.load` reads `swVersion` from. Only the
/// head of the stream is scanned: the document element is the first thing in the file.
pub fn root_attr(xml: &str, attr: &str) -> Option<String> {
    let mut cut = xml.len().min(4096);
    while cut > 0 && !xml.is_char_boundary(cut) {
        cut -= 1;
    }
    elements(&xml[..cut]).into_iter().next()?.attr(attr).map(str::to_string)
}

/// The file name of a stored path, which is absolute on the machine that saved the assembly.
/// SolidWorks writes Windows separators; both are taken.
pub fn base_name(path: &str) -> &str {
    path.rsplit(['/', '\\']).next().unwrap_or(path)
}

/// The file name without its extension, which is what a component is called.
pub fn document_name(path: &str) -> String {
    let b = base_name(path);
    match b.rfind('.') {
        Some(i) if i > 0 => b[..i].to_string(),
        _ => b.to_string(),
    }
}

fn yes(v: Option<&str>) -> bool {
    v == Some("YES")
}

/// Whitespace-separated numbers, as `_floats` reads them: none when the text is absent, empty, or
/// holds a value that is not a number.
pub fn floats(v: Option<&str>) -> Option<Vec<f64>> {
    let s = v?.trim();
    if s.is_empty() {
        return None;
    }
    s.split_whitespace().map(|t| t.parse::<f64>().ok()).collect()
}

/// One element: its tag, its attributes, and how deep it sits in the document.
#[derive(Debug, Clone)]
pub struct Elem {
    pub name: String,
    pub attrs: Vec<(String, String)>,
    pub depth: usize,
}

impl Elem {
    pub fn attr(&self, name: &str) -> Option<&str> {
        self.attrs.iter().find(|(k, _)| k == name).map(|(_, v)| v.as_str())
    }
}

/// Every element in document order, with its depth.
///
/// A self-closing tag takes no depth. An end tag unwinds the stack to its own name, so unbalanced
/// markup cannot make later elements look deeper than they are. Declarations (`<?xml`), comments
/// (`<!--`), doctypes (`<!DOCTYPE`) and any text between tags are skipped; a `>` inside a comment
/// or a doctype's internal subset ends the skip early, which no SolidWorks stream is known to hit.
pub fn elements(xml: &str) -> Vec<Elem> {
    let b = xml.as_bytes();
    let mut out: Vec<Elem> = Vec::new();
    let mut stack: Vec<String> = Vec::new();
    let mut i = 0;
    while i < b.len() {
        if b[i] != b'<' {
            i += 1;
            continue;
        }
        if matches!(b.get(i + 1), Some(b'!') | Some(b'?')) {
            i = xml[i + 2..].find('>').map(|k| i + k + 2).unwrap_or(b.len());
            continue;
        }
        // Find the tag's `>`, staying out of quoted attribute values.
        let mut j = i + 1;
        let mut quote: Option<u8> = None;
        while j < b.len() {
            let c = b[j];
            match quote {
                Some(q) if c == q => quote = None,
                Some(_) => {}
                None if c == b'"' || c == b'\'' => quote = Some(c),
                None if c == b'>' => break,
                None => {}
            }
            j += 1;
        }
        let inner = &xml[i + 1..j.min(b.len())];
        let closing = inner.trim_start().starts_with('/');
        let body = inner.trim().trim_start_matches('/').trim_end_matches('/').trim_end();
        let raw_name: String = body
            .chars()
            .take_while(|c| !c.is_whitespace() && *c != '/')
            .collect();
        let self_closed = !closing && inner.trim_end().ends_with('/');
        let name = raw_name.rsplit(':').next().unwrap_or("").to_string();
        if closing {
            match stack.iter().rposition(|p| *p == name) {
                Some(at) => stack.truncate(at),
                // An end tag with no open partner: `ElementTree` would refuse the document. Close
                // the innermost element instead, so it cannot leave later elements too deep.
                None => {
                    stack.pop();
                }
            }
        } else if !name.is_empty() {
            let attrs = parse_attrs(&body[raw_name.len()..]);
            out.push(Elem { name: name.clone(), attrs, depth: stack.len() });
            if !self_closed {
                stack.push(name);
            }
        }
        i = (j + 1).min(b.len());
    }
    out
}

/// `name="value"` pairs from the text after an element's tag name, with the five predefined XML
/// entities resolved. A valueless attribute is skipped rather than guessed at; a missing opening
/// quote or an unterminated value stops the element's attributes there, which is where
/// `ElementTree` would have refused the document.
pub(crate) fn parse_attrs(body: &str) -> Vec<(String, String)> {
    let b = body.as_bytes();
    let mut out = Vec::new();
    let mut i = 0;
    while i < b.len() {
        while i < b.len() && (b[i].is_ascii_whitespace() || b[i] == b'/') {
            i += 1;
        }
        let name_at = i;
        while i < b.len() && !b[i].is_ascii_whitespace() && b[i] != b'=' {
            i += 1;
        }
        let raw = &body[name_at..i];
        if raw.is_empty() {
            break;
        }
        while i < b.len() && b[i].is_ascii_whitespace() {
            i += 1;
        }
        if b.get(i) != Some(&b'=') {
            continue; // a valueless token: keep scanning, ElementTree would have raised
        }
        i += 1;
        while i < b.len() && b[i].is_ascii_whitespace() {
            i += 1;
        }
        let quote = match b.get(i) {
            Some(q @ (b'"' | b'\'')) => *q,
            _ => break,
        };
        let value_at = i + 1;
        match body[value_at..].find(quote as char) {
            Some(off) => {
                out.push((
                    raw.rsplit(':').next().unwrap_or(raw).to_string(),
                    unescape(&body[value_at..value_at + off]),
                ));
                i = value_at + off + 1;
            }
            None => break,
        }
    }
    out
}

/// The predefined XML entities plus numeric character references (`&#10;`, `&#x20AC;`), as
/// `ElementTree` resolves them. An unknown or malformed reference keeps its `&` and is copied as
/// text rather than guessed at.
pub(crate) fn unescape(v: &str) -> String {
    if !v.contains('&') {
        return v.to_string();
    }
    const ENTS: [(&str, char); 5] =
        [("&quot;", '"'), ("&apos;", '\''), ("&lt;", '<'), ("&gt;", '>'), ("&amp;", '&')];
    let mut out = String::with_capacity(v.len());
    let mut rest = v;
    while let Some(at) = rest.find('&') {
        out.push_str(&rest[..at]);
        let tail = &rest[at..];
        if let Some((entity, ch)) = ENTS.iter().find(|(e, _)| tail.starts_with(e)) {
            out.push(*ch);
            rest = &tail[entity.len()..];
            continue;
        }
        // &#123; or &#x1F;
        let hex = tail.starts_with("&#x") || tail.starts_with("&#X");
        let head = if hex { "&#x" } else { "&#" };
        match tail.strip_prefix(head).and_then(|r| r.find(';')) {
            Some(end) => {
                let digits = &tail[head.len()..head.len() + end];
                let code = u32::from_str_radix(digits, if hex { 16 } else { 10 }).ok();
                match code.and_then(char::from_u32) {
                    Some(c) => {
                        out.push(c);
                        rest = &tail[head.len() + end + 1..];
                    }
                    None => {
                        out.push('&');
                        rest = &tail[1..];
                    }
                }
            }
            None => {
                out.push('&');
                rest = &tail[1..];
            }
        }
    }
    out.push_str(rest);
    out
}

/// The elements directly inside `elems[at]`, in document order.
fn children<'a>(elems: &'a [Elem], at: usize) -> impl Iterator<Item = &'a Elem> + 'a {
    let depth = elems[at].depth;
    (at + 1..elems.len())
        .map(move |k| &elems[k])
        .take_while(move|e| e.depth > depth)
        .filter(move|e| e.depth == depth + 1)
}

/// The component tree of an assembly's `COMPINSTANCETREE` text.
pub fn parse_tree(xml: &str) -> Tree {
    let elems = elements(xml);
    let files: Vec<&Elem> = elems.iter().filter(|e| e.name == "swFile").collect();
    let mut tree = Tree::default();
    // The document element carries the version that saved the file.
    tree.sw_version = elems.first().and_then(|e| e.attr("swVersion")).unwrap_or("").to_string();
    for (at, m) in elems.iter().enumerate().filter(|(_, e)| e.name == "swModel") {
        let f = m.attr("swFileRef").and_then(|r| files.iter().find(|f| f.attr("id") == Some(r)));
        let md = ModelDef {
            id: m.attr("id").unwrap_or("").to_string(),
            name: m.attr("swName").unwrap_or("").to_string(),
            configuration: m.attr("swConfigurationName").unwrap_or("").to_string(),
            file_path: f.and_then(|f| f.attr("swPath")).unwrap_or("").to_string(),
            doc_type: f.and_then(|f| f.attr("swDocType")).unwrap_or("").to_string(),
            bbox: floats(m.attr("swBoundingBox")).unwrap_or_default(),
            refs: children(&elems, at)
                .filter(|c| c.name == "swReference")
                .map(|r| Reference {
                    id: r.attr("id").unwrap_or("").to_string(),
                    name: r.attr("swName").unwrap_or("").to_string(),
                    number: r.attr("swReferenceNumber").and_then(|s| s.trim().parse::<i64>().ok()).unwrap_or(0),
                    model_ref: r.attr("swModelRef").unwrap_or("").to_string(),
                    configuration: r.attr("swConfigurationName").unwrap_or("").to_string(),
                    suppressed: yes(r.attr("swSuppressed")),
                    hidden: yes(r.attr("swHidden")),
                    exclude_from_bom: yes(r.attr("swExcludeFromBOM")),
                    virtual_component: yes(r.attr("swIsVirtualComponent")),
                    transform: floats(r.attr("swTransform")).filter(|t| t.len() == 16).unwrap_or_default(),
                })
                .collect(),
        };
        if !tree.models.contains_key(&md.id) {
            tree.order.push(md.id.clone());
        }
        tree.models.insert(md.id.clone(), md);
    }
    // The root: the configuration's model, else the one nobody references.
    let mut root = String::new();
    for c in elems.iter().filter(|e| e.name == "swConfiguration") {
        if let Some(r) = c.attr("swModelRef") {
            if tree.models.contains_key(r) {
                root = r.to_string();
                if yes(c.attr("swMostRecentConfiguration")) {
                    break;
                }
            }
        }
    }
    if root.is_empty() {
        let used: Vec<&str> = tree.models.values().flat_map(|m| m.refs.iter().map(|r| r.model_ref.as_str())).collect();
        root = tree
            .order
            .iter()
            .find(|id| !used.iter().any(|u| u == id))
            .or_else(|| tree.order.first())
            .cloned()
            .unwrap_or_default();
    }
    tree.root = root;
    tree
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The shape `COMPINSTANCETREE` has: files, definitions with their placed instances.
    const SAMPLE: &str = r#"<?xml version="1.0" encoding="UTF-8" ?>
<swComponentTree swVersion="14000">
  <swFile id="F1" swPath="C:\Solidworks\Bracket.SLDPRT" swDocType="Part"/>
  <swFile id="F2" swPath="C:\Solidworks\Sub &amp; Parts.SLDASM" swDocType="Assembly"/>
  <swFile id="F3" swPath="C:\Solidworks\Top.SLDASM" swDocType="Assembly"/>
  <swModel id="M1" swName="Bracket" swFileRef="F1" swBoundingBox="0 0.01 -2 3 4 5"/>
  <swModel id="M2" swName="Sub" swFileRef="F2" swConfigurationName="Default">
    <swReference id="R1" swName="Bracket" swReferenceNumber="3" swModelRef="M1" swSuppressed="YES"
                 swTransform="1 0 0 0 0 1 0 0 0 0 1 0 0.01 0.02 0.03 1"/>
  </swModel>
  <swModel id="M3" swName="Top" swFileRef="F3">
    <swReference id="R2" swName="Sub" swModelRef="M2" swHidden="YES" swIsVirtualComponent="YES"/>
    <swReference id="R3" swName="Nothing" swModelRef="M9"/>
  </swModel>
  <swConfiguration swModelRef="M3" swMostRecentConfiguration="YES"/>
</swComponentTree>"#;

    #[test]
    fn tree_reads_files_definitions_and_placements() {
        let t = parse_tree(SAMPLE);
        assert_eq!(t.root, "M3", "the configuration names the top definition");
        assert_eq!(t.sw_version, "14000", "the document element carries the version");
        assert_eq!(t.models.len(), 3);
        let sub = t.get("M2").unwrap();
        assert_eq!(sub.file_path, r"C:\Solidworks\Sub & Parts.SLDASM", "entities are resolved");
        assert_eq!(sub.doc_type, "Assembly");
        assert_eq!(sub.configuration, "Default");
        assert_eq!(t.get("M1").unwrap().bbox, vec![0.0, 0.01, -2.0, 3.0, 4.0, 5.0]);
        assert_eq!(t.get("M1").unwrap().refs.len(), 0, "a part has no children");
        let r = &sub.refs[0];
        assert_eq!((r.name.as_str(), r.number, r.model_ref.as_str()), ("Bracket", 3, "M1"));
        assert!(r.suppressed && !r.hidden);
        assert_eq!(r.transform.len(), 16);
        let top = t.get("M3").unwrap();
        assert_eq!(top.refs.len(), 2, "only the direct children of the model");
        assert!(top.refs[0].hidden && top.refs[0].virtual_component);
        assert_eq!(top.refs[0].number, 0, "a reference without a number is 0");
        assert_eq!(top.refs[1].transform, Vec::<f64>::new(), "no transform is no numbers");
    }

    #[test]
    fn elements_keep_depth_and_stop_children_at_the_parent() {
        let e = elements("<a><b><c/></b><b/></a>");
        let names: Vec<(usize, &str)> = e.iter().map(|x| (x.depth, x.name.as_str())).collect();
        assert_eq!(names, vec![(0, "a"), (1, "b"), (2, "c"), (1, "b")]);
        let t = parse_tree("<x><swModel id=\"M\"><swReference swModelRef=\"in\"/><w><swReference swModelRef=\"deep\"/></w></swModel></x>");
        assert_eq!(t.get("M").unwrap().refs.len(), 1, "a grandchild is not a reference of the model");
    }

    #[test]
    fn unbalanced_markup_does_not_shift_later_depths() {
        let e = elements("<a></b><c att=\"1\"/>");
        assert_eq!(e.len(), 2, "the stray end tag is not an element of its own");
        assert_eq!(e[1].depth, 0, "it closes the innermost open element instead");
        assert_eq!(e[1].attr("att"), Some("1"));
    }
}
