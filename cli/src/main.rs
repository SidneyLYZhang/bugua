//! 可执行入口：收集参数、打印结果与警告、设置退出码。

use std::io::Write;

fn main() {
    // Windows 下参数可能含非 Unicode；用 lossy 转换避免 args() 直接 panic。
    let argv: Vec<String> = std::env::args_os()
        .skip(1)
        .map(|arg| arg.to_string_lossy().into_owned())
        .collect();
    let env = bugua::Env::from_process();
    let wants_json = argv.iter().any(|arg| arg == "--json");

    match bugua::execute(&argv, &env) {
        Ok(output) => {
            for warning in &output.warnings {
                eprintln!("{warning}");
            }
            let mut stdout = std::io::stdout().lock();
            let _ = stdout.write_all(output.text.as_bytes());
            let _ = stdout.flush();
        }
        Err(err) => {
            eprintln!("错误：{}", err.message);
            if wants_json {
                let mut stdout = std::io::stdout().lock();
                let _ = stdout.write_all(bugua::cli::error_json(&err.message).as_bytes());
                let _ = stdout.flush();
            }
            std::process::exit(err.exit_code());
        }
    }
}
