import pytest

from app.agent.resume_policy import checkpoint_action

IDENTITY = dict(task_id="a", base_commit="abc", repo_path="/repo", goal="fix", mode="mock")
VALUES = dict(task_id="a", base_commit="abc", repo_path="/repo", user_goal="fix", mode="mock")


@pytest.mark.parametrize("node,action", [("select_action", "resume"),
                                        ("human_review", "restore_review")])
def test_safe_checkpoint(node, action):
    assert checkpoint_action({"values": VALUES, "next": [node]}, **IDENTITY) == action


@pytest.mark.parametrize("node", ["execute_tool", "verify_patch", "unknown"])
def test_side_effect_not_replayed(node):
    with pytest.raises(ValueError, match="side effect"):
        checkpoint_action({"values": VALUES, "next": [node]}, **IDENTITY)


def test_identity_and_final_state():
    with pytest.raises(ValueError, match="identity"):
        checkpoint_action({"values": VALUES, "next": ["select_action"]},
                          **dict(IDENTITY, base_commit="different"))
    assert checkpoint_action({"values": dict(VALUES, final_report="{}", task_status="completed"),
                              "next": []}, **IDENTITY) == "restore_final"
