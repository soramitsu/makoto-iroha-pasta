//! Run the checked group test program in the ordinary reference interpreter with a larger step allowance.
use makoto_interp::{Interpreter, Limits, Outcome};
use std::{io, path::PathBuf};

fn main() {
    let package = PathBuf::from(
        std::env::args_os()
            .nth(1)
            .expect("conformance package path"),
    );
    let checked = kamotsu::load(&package).unwrap_or_else(|_| {
        panic!(
            "group conformance package must type-check: {}",
            package.display()
        )
    });
    let vm = Interpreter::new(checked.program())
        .expect("valid Core program")
        .with_limits(Limits {
            max_steps: 500_000_000,
            ..Limits::default()
        });
    let result = vm
        .run_entry_with_io(&mut io::stdin(), &mut io::stdout())
        .expect("interpreter execution must finish");
    assert!(
        matches!(result.run.outcome, Outcome::Returned(_)),
        "{:?}",
        result.run.outcome
    );
    assert!(
        result.run.contracts_ok(),
        "contract or specification domain failure"
    );
    assert_eq!(result.exit_status, Some(0));
}
