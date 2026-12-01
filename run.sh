#!/usr/bin/env bash
# Usage:
#   ./run.sh                      full demo of all stages
#   ./run.sh -c config.toml -s 5  run the tool with given arguments
cd "$(dirname "$0")" || exit 1

if [ "$#" -gt 0 ]; then
    exec python3 -m src.main "$@"
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

make_config() {
    # make_config FILE NAME REPO TEST_MODE VERSION DEPTH
    printf 'package_name = %s\nrepo_url = %s\ntest_mode = %s\n' \
        "$2" "$3" "$4" > "$TMP_DIR/$1"
    printf 'package_version = %s\nmax_depth = %s\n' "$5" "$6" \
        >> "$TMP_DIR/$1"
}

run() {
    echo "\$ python3 -m src.main $*"
    python3 -m src.main "$@"
    echo "(exit code: $?)"
    echo
}

test_config() {
    # test_config FILE GRAPH DEPTH
    make_config "$1" '"A"' "\"test_data/$2.txt\"" true '"1.0.0"' "$3"
}

echo "=== Unit tests ==="
python3 -m unittest discover -s tests -p "test_*.py" || exit 1
echo

echo "=== Stage 1: configuration parameters ==="
run -c config.toml -s 1

echo "=== Stage 1: error handling for every parameter ==="
make_config e1.toml '""' '"https://index.crates.io"' false '"1.0.0"' 1
run -c "$TMP_DIR/e1.toml" -s 1
make_config e2.toml '"serde"' '"index.crates.io"' false '"1.0.0"' 1
run -c "$TMP_DIR/e2.toml" -s 1
make_config e3.toml '"serde"' '"https://index.crates.io"' '"yes"' '"1.0.0"' 1
run -c "$TMP_DIR/e3.toml" -s 1
make_config e4.toml '"serde"' '"https://index.crates.io"' false '"latest"' 1
run -c "$TMP_DIR/e4.toml" -s 1
make_config e5.toml '"serde"' '"https://index.crates.io"' false '"1.0.0"' -1
run -c "$TMP_DIR/e5.toml" -s 1
run -c "$TMP_DIR/missing.toml" -s 1

echo "=== Stage 2: direct dependencies (crates.io) ==="
run -c config.toml -s 2
make_config e6.toml '"serde"' '"https://index.crates.io"' false '"9.9.9"' 1
run -c "$TMP_DIR/e6.toml" -s 2
make_config e7.toml '"no-such-crate-xyz"' '"https://index.crates.io"' \
    false '"1.0.0"' 1
run -c "$TMP_DIR/e7.toml" -s 2

echo "=== Stage 3: BFS graph on test repositories ==="
test_config linear.toml linear 2
run -c "$TMP_DIR/linear.toml" -s 3
for graph in branching cyclic self_loop missing; do
    test_config "$graph.toml" "$graph" 10
    run -c "$TMP_DIR/$graph.toml" -s 3
done
make_config e8.toml '"A"' '"test_data/nope.txt"' true '"1.0.0"' 3
run -c "$TMP_DIR/e8.toml" -s 3

echo "=== Stage 4: loading order ==="
for graph in branching cyclic self_loop; do
    run -c "$TMP_DIR/$graph.toml" -s 4
done
run -c config.toml -s 4

echo "=== Stage 5: visualization (D2 + ASCII tree + SVG) ==="
run -c "$TMP_DIR/cyclic.toml" -s 5 -o output/test_cyclic
for crate in serde serde_json clap; do
    run -c "docs/examples/$crate.toml" -s 5 -o "output/$crate"
done
