from typing import Dict, List, Tuple  # noqa: UP035

IGNORE_TEMPLATES: Dict[str, List[str]] = {  # noqa: UP006
    "python": [
        "__pycache__/",
        "*.py[cod]",
        "*$py.class",
        ".venv/",
        "venv/",
        "env/",
        "build/",
        "dist/",
        "*.egg-info/",
        ".eggs/",
        ".mypy_cache/",
        ".pytest_cache/",
        ".ruff_cache/",
        "*.log",
    ],
    "java": [
        "*.class",
        "*.jar",
        "*.war",
        "*.ear",
        "target/",
        ".gradle/",
        "build/",
        "out/",
        ".idea/",
        "*.iml",
    ],
    "kotlin": [
        "*.class",
        "build/",
        ".gradle/",
        "out/",
        ".idea/",
        "*.iml",
        "local.properties",
    ],
    "cpp": [
        "*.o",
        "*.obj",
        "*.exe",
        "*.out",
        "*.a",
        "*.so",
        "*.dylib",
        "*.dll",
        "build/",
        "cmake-build-*/",
        "CMakeFiles/",
        "CMakeCache.txt",
        "*.ilk",
        "*.pdb",
    ],
    "c": [
        "*.o",
        "*.obj",
        "*.exe",
        "*.out",
        "*.a",
        "*.so",
        "*.dylib",
        "build/",
        "*.gch",
    ],
    "javascript": [
        "node_modules/",
        "npm-debug.log*",
        "yarn-debug.log*",
        "yarn-error.log*",
        "dist/",
        "build/",
        ".next/",
        ".nuxt/",
        ".cache/",
        "coverage/",
        ".env",
        ".env.local",
    ],
    "typescript": [
        "node_modules/",
        "npm-debug.log*",
        "dist/",
        "build/",
        ".next/",
        ".cache/",
        "coverage/",
        "*.tsbuildinfo",
        ".env",
        ".env.local",
    ],
    "go": [
        "*.exe",
        "*.exe~",
        "*.dll",
        "*.so",
        "*.dylib",
        "*.test",
        "*.out",
        "bin/",
        "vendor/",
        "coverage.out",
    ],
    "rust": [
        "/target/",
        "**/*.rs.bk",
        "*.pdb",
    ],
    "csharp": [
        "bin/",
        "obj/",
        "*.user",
        "*.suo",
        ".vs/",
        "*.dll",
        "*.pdb",
        "packages/",
    ],
    "ruby": [
        "*.gem",
        ".bundle/",
        "vendor/bundle/",
        "log/",
        "tmp/",
        ".yardoc/",
        "_yardoc/",
        "coverage/",
    ],
    "php": [
        "vendor/",
        ".env",
        "*.log",
        "/.phpunit.cache/",
    ],
    "swift": [
        ".build/",
        "DerivedData/",
        ".swiftpm/",
        "*.xcodeproj/",
    ],
    "dart": [
        ".dart_tool/",
        ".packages",
        "build/",
        ".flutter-plugins",
        ".flutter-plugins-dependencies",
    ],
}


def resolve_templates(names: List[str]) -> Tuple[List[str], List[str]]:  # noqa: UP006
    """Turns template names into .rewindignore lines. Returns (lines, unknown_names)."""
    lines: List[str] = []  # noqa: UP006
    unknown: List[str] = []  # noqa: UP006
    for raw_name in names:
        key = raw_name.strip().lower()
        if not key:
            continue
        if key not in IGNORE_TEMPLATES:
            unknown.append(raw_name.strip())
            continue
        lines.append(f"# --- {key} ---")
        lines.extend(IGNORE_TEMPLATES[key])
        lines.append("")
    return lines, unknown
