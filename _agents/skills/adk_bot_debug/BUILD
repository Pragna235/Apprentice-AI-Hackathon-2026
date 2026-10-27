load("//learning/gemini/agents/skill_rules:skills.bzl", "agent_skill")
load("//learning/gemini/agents/skills/skill_creator/scripts:skill_defs.bzl", "validate_skill_test")

package(
    default_applicable_licenses = ["//third_party/py/google/adk:package_license"],
    default_visibility = [
        "//third_party/py/google/adk:__subpackages__",
    ],
)

licenses(["notice"])

agent_skill(
    name = "adk-bot-debug",
    srcs = [
        "SKILL.md",
        "references/local-verification.md",
    ],
)

validate_skill_test(
    name = "validate_adk_bot_debug_test",
)
