#[test]
fn named_cases() {
    let cases: Vec<serde_json::Value> = serde_json::from_str(include_str!("cases.json")).unwrap();
    for case in &cases {
        let text = match case["text"].as_str() {
            Some(text) => text.to_string(),
            None => {
                let margin = " ".repeat(case["margin"].as_u64().unwrap() as usize);
                let width = case["width"].as_u64().unwrap() as usize;
                case["lines"].as_array().unwrap().iter()
                    .map(|line| format!("{:<width$}", format!("{margin}{}", line.as_str().unwrap())))
                    .collect::<Vec<_>>().join("\n")
            }
        };
        let want = case["cleaned"].as_str().map(str::to_string);
        assert_eq!(clipclean::cleaned(&text), want, "{} ({})", case["name"], case["source"]);
    }
}
