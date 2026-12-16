import copy

import pytest

from tools.audit_sdk_candidate import blob_id, verify_tree
from tools.compare_sdk_source import ComparisonRejected

TREE = "a" * 40


def fixture():
    files = {"hello.txt": b"hello\n"}
    tree = {"sha": TREE, "truncated": False, "tree": [
        {"path": "hello.txt", "type": "blob", "mode": "100644", "size": 6,
         "sha": "ce013625030ba8dba906f756967f9e9ca394464a"}]}
    return files, tree


def test_exact_tree_membership_and_blob():
    files, tree = fixture()
    assert blob_id(files["hello.txt"]) == tree["tree"][0]["sha"]
    verify_tree(files, tree, TREE)


@pytest.mark.parametrize("case", ["missing", "extra", "modified", "size", "truncated",
                                  "wrong_tree", "duplicate", "symlink", "submodule"])
def test_tree_rejects_bad_evidence(case):
    files, original = fixture()
    tree = copy.deepcopy(original)
    if case == "missing":
        files.clear()
    elif case == "extra":
        files["extra"] = b""
    elif case == "modified":
        files["hello.txt"] = b"HELLO\n"
    elif case == "size":
        tree["tree"][0]["size"] = 5
    elif case == "truncated":
        tree["truncated"] = True
    elif case == "wrong_tree":
        tree["sha"] = "b" * 40
    elif case == "duplicate":
        tree["tree"].append(copy.deepcopy(tree["tree"][0]))
    elif case == "symlink":
        tree["tree"][0]["mode"] = "120000"
    else:
        tree["tree"][0]["type"] = "commit"
        tree["tree"][0]["mode"] = "160000"
    with pytest.raises(ComparisonRejected):
        verify_tree(files, tree, TREE)
    original_files, original_tree = fixture()
    verify_tree(original_files, original_tree, TREE)
