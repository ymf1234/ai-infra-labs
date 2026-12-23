//! 第 8 课。用 Rust 标准库做一份能拒绝溢出的咖啡店报表。
//! 输入是完整小票。成功行中的名称和报错时的名称都借自原文。
use std::collections::HashMap;
use std::process::ExitCode;

type Rows<'a> = Vec<(&'a str, u8)>;

fn report<'a>(receipt: &'a str) -> Result<Rows<'a>, &'a str> {
    let mut sales: HashMap<&str, u8> = HashMap::new();
    for drink in receipt.split_whitespace() {
        let current = sales.entry(drink).or_insert(0);
        let after = current.checked_add(1).ok_or(drink)?;
        *current = after;
    }

    // 先读完整张小票，成功后才生成可打印的行。每种饮品只有一行。
    let mut table: Rows<'a> = sales.into_iter().collect();
    table.sort_unstable_by_key(|&(drink, _)| drink);
    Ok(table)
}

fn main() -> ExitCode {
    let words: Vec<_> = std::env::args().skip(1).collect();
    let source = if words.is_empty() {
        String::from("tea coffee tea")
    } else {
        words.join(" ")
    };
    match report(&source) {
        Ok(rows) => {
            for (drink, cups) in rows {
                println!("{drink} {cups}");
            }
            ExitCode::SUCCESS
        }
        Err(drink) => {
            eprintln!("超过 255 杯，报表未导出。首个超限饮品为 {drink}");
            ExitCode::from(2)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::report;

    #[test]
    fn no_tokens_means_no_rows() {
        assert_eq!(report(""), Ok(vec![]));
        assert_eq!(report("  \t\n\u{3000}"), Ok(vec![]));
    }

    #[test]
    fn preserves_case_and_punctuation() {
        assert_eq!(
            report("tea Tea tea!"),
            Ok(vec![("Tea", 1), ("tea", 1), ("tea!", 1)])
        );
    }

    #[test]
    fn splits_whitespace_including_unicode() {
        assert_eq!(report("tea\t\ntea"), Ok(vec![("tea", 2)]));
        assert_eq!(report("茶\u{3000}茶"), Ok(vec![("茶", 2)]));
    }

    #[test]
    fn rows_ignore_arrival_order() {
        for text in ["tea coffee tea", "coffee tea tea", "tea tea coffee"] {
            assert_eq!(report(text), Ok(vec![("coffee", 1), ("tea", 2)]));
        }
    }

    #[test]
    fn checks_each_name_separately() {
        let receipt = "tea coffee ".repeat(255);
        assert_eq!(report(&receipt), Ok(vec![("coffee", 255), ("tea", 255)]));
    }

    #[test]
    fn rejects_first_overflow_in_input_order() {
        let base = "tea coffee ".repeat(255);
        assert_eq!(report(&format!("{base}tea coffee")), Err("tea"));
        assert_eq!(report(&format!("{base}coffee tea")), Err("coffee"));
    }

    #[test]
    fn both_result_paths_borrow_input() {
        let text = String::from("milk tea");
        let table = report(&text).unwrap();
        assert_eq!(table[0].0.as_ptr(), text.as_ptr());
        let busy = "tea ".repeat(256);
        let name = report(&busy).unwrap_err();
        assert_eq!(name, "tea");
        assert_eq!(
            name.as_ptr(),
            busy.split_whitespace().last().unwrap().as_ptr()
        );
    }

    #[test]
    fn compare_with_an_independent_small_menu() {
        // 用掩码生成 511 张小票。基准答案由位数给出，不重复实现哈希表更新。
        let mut checked = 0;
        for size in 0..=8 {
            for mask in 0u16..(1 << size) {
                let drinks: Vec<_> = (0..size)
                    .map(|i| {
                        if mask & (1 << i) == 0 {
                            "tea"
                        } else {
                            "coffee"
                        }
                    })
                    .collect();
                let coffees = mask.count_ones() as u8;
                let teas = size as u8 - coffees;
                let mut expected = vec![("coffee", coffees), ("tea", teas)];
                expected.retain(|&(_, count)| count != 0);
                let receipt = drinks.join(" ");
                assert_eq!(report(&receipt), Ok(expected), "{receipt:?}");
                checked += 1;
            }
        }
        assert_eq!(checked, 511);
    }
}
