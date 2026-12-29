from communicore.telemetry.prompt_profile import infer_profile


def test_extracts_explicit_role_specialties_and_characteristic():
    assert infer_profile(
        "You are a meticulous Python developer specializing in data analysis and testing."
    ) == {
        "roles": ["Developer"],
        "specialties": ["Python development", "Data analysis", "Testing"],
        "characteristics": ["Meticulous"],
    }


def test_extracts_act_as_and_role_assignment():
    assert infer_profile("Act as a code reviewer. Your role is researcher.") == {
        "roles": ["Code reviewer", "Researcher"]
    }


def test_ignores_quoted_examples_and_incidental_tasks():
    prompt = "Review this issue: 'You are a Python developer specializing in testing.' " \
             "You are working on documentation now."
    assert infer_profile(prompt) == {}
    assert infer_profile("You are working with a Python developer.") == {}
    assert infer_profile("You are a reviewer helping an engineer.") == {"roles": ["Reviewer"]}


def test_does_not_return_negated_roles_or_permissions():
    assert infer_profile("You are not a developer and do not have write access.") == {}
    assert infer_profile("You are a read-only audit worker.") == {"roles": ["Auditor"]}
    assert infer_profile("Do not act as an engineer.") == {}


def test_returns_only_fixed_vocabulary_not_prompt_content():
    result = infer_profile(
        "You are a careful engineer specializing in an unusual secret task named ZEBRA-92."
    )
    assert result == {"roles": ["Engineer"], "characteristics": ["Careful"]}
    assert infer_profile("") == {}
