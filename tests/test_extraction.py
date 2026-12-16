import os
import glob
import traceback

def test_syntax_of_extracted_files():
    core_dir = "backend/core"
    python_files = glob.glob(os.path.join(core_dir, "*.py"))

    assert python_files, "No Python files found to test."

    failures = 0

    for filepath in python_files:
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                source = f.read()
            compile(source, filepath, 'exec')
        except SyntaxError:
            print(f"Syntax error in {filepath}:")
            traceback.print_exc()
            failures += 1
        except Exception as e:
            print(f"Other error reading {filepath}: {e}")
            failures += 1

    assert failures == 0, f"Failed with {failures} syntax errors."
    print("All extracted files have valid syntax!")


if __name__ == "__main__":
    try:
        test_syntax_of_extracted_files()
    except AssertionError as exc:
        print(exc)
        raise SystemExit(1)
    raise SystemExit(0)
