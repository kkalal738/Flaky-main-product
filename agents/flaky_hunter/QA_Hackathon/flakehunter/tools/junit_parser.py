"""Parse JUnit XML test results into TestFailure objects"""
import xml.etree.ElementTree as ET
from pathlib import Path
from flakehunter.state import TestFailure


def parse_junit_xml(xml_path: str | Path) -> list[TestFailure]:
    """Parse a JUnit XML file and return all failing/erroring testcases."""
    xml_path = Path(xml_path)
    if not xml_path.exists():
        raise FileNotFoundError(f"JUnit XML not found: {xml_path}")

    tree = ET.parse(xml_path)
    root = tree.getroot()

    # Root may be <testsuites> or <testsuite>
    testsuites = root.findall("testsuite") if root.tag == "testsuites" else [root]

    failures: list[TestFailure] = []
    for suite in testsuites:
        for case in suite.findall("testcase"):
            failure_elem = case.find("failure")
            error_elem = case.find("error")

            if failure_elem is None and error_elem is None:
                continue  # passed

            elem = failure_elem if failure_elem is not None else error_elem
            error_type = elem.get("type", "Failure")
            error_message = elem.get("message", "")
            stack_trace = (elem.text or "").strip()

            classname = case.get("classname", "")
            name = case.get("name", "")
            file_attr = case.get("file", "")

            # Derive file_path from classname if file attribute missing
            file_path = file_attr or _derive_file_path(classname)
            # pytest-style test id
            full_name = f"{file_path}::{name}" if file_path else f"{classname}::{name}"

            failures.append(TestFailure(
                name=full_name,
                file_path=file_path,
                classname=classname,
                stack_trace=stack_trace,
                error_type=error_type,
                error_message=error_message,
            ))

    return failures


def _derive_file_path(classname: str) -> str:
    """Convert 'tests.test_foo' to 'tests/test_foo.py'."""
    if not classname:
        return ""
    return classname.replace(".", "/") + ".py"
