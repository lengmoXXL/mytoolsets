import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Validate regression case sections")
    parser.add_argument("cases", type=Path)
    args = parser.parse_args()

    case_list = args.cases
    skill = case_list.parents[1] / "SKILL.md"
    sections = {line[3:] for line in skill.read_text().splitlines() if line.startswith("## ")}
    for case, section in json.loads(case_list.read_text()).items():
        if section not in sections:
            parser.error(f"{case} references an unknown section {section!r}")
        print(case)


if __name__ == "__main__":
    main()
