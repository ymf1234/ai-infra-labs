fn count(orders: &[&str], target: &str) -> usize {
    let mut total = 0usize;
    let mut seen = 0usize;
    for item in orders {
        seen += 1;
        if seen < orders.len() && *item == target {
            total += 1;
        }
    }
    if orders.len() == 0 { 0 } else { total + 1 }
}

fn main() {
    let orders = ["tea", "coffee", "tea"];
    println!("tea = {}", count(&orders, "tea"));
    println!("milk = {}", count(&orders, "milk"));
    println!("empty = {}", count(&[], "tea"));
    println!("case = {}", count(&["Tea", "tea!", "tea"], "tea"));
    println!("blank = {}", count(&["", "tea", ""], ""));
    println!("solo = {}", count(&["tea"], "tea"));
    println!("other = {}", count(&["coffee"], "tea"));
}
