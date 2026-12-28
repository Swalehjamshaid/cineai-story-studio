"""Regression tests for screenplay validation using the production schema."""
import unittest

from cineai.story import validate_story


def valid_story(scene_count=1):
    characters = [{
        "name": "Mira",
        "description": "A curious young explorer with a blue coat, expressive eyes, and a small backpack.",
        "role": "protagonist",
    }]
    scenes = []
    for index in range(scene_count):
        scenes.append({
            "title": f"Scene {index + 1}",
            "description": (
                "Mira enters the old garden, notices a glowing map near the fountain, "
                "and carefully approaches it while listening for movement nearby."
            ),
            "visual_prompt": (
                "A moonlit garden with a stone fountain, layered trees, glowing map, "
                "soft blue light, detailed foreground plants, and Mira in the center."
            ),
            "narration": (
                "Mira discovers a mysterious map and decides to follow its first clue "
                "before the light fades from the garden."
            ),
            "action": "Mira walks to the fountain, picks up the map, and studies its markings.",
            "camera": "Wide establishing shot followed by a slow medium push-in.",
            "characters_present": ["Mira"],
            "dialogue": [],
            "props": ["map"],
        })
    return {"title": "The Garden Map", "characters": characters, "scenes": scenes}


class StoryValidationTests(unittest.TestCase):
    def test_valid_story(self):
        validate_story(valid_story(), 1)

    def test_reject_wrong_scene_count(self):
        with self.assertRaisesRegex(ValueError, "exactly 1 scenes"):
            validate_story(valid_story(0), 1)

    def test_reject_missing_scene_field(self):
        data = valid_story()
        del data["scenes"][0]["camera"]
        with self.assertRaisesRegex(ValueError, "missing 'camera'"):
            validate_story(data, 1)

    def test_reject_missing_character_bible(self):
        data = valid_story()
        data["characters"] = []
        with self.assertRaisesRegex(ValueError, "character bible"):
            validate_story(data, 1)

    def test_reject_unknown_scene_character(self):
        data = valid_story()
        data["scenes"][0]["characters_present"] = ["Unknown"]
        with self.assertRaisesRegex(ValueError, "missing from the character bible"):
            validate_story(data, 1)


if __name__ == "__main__":
    unittest.main()


def test_fallback_story_supports_long_form_scene_counts():
    from cineai.story import _fallback_story, validate_story
    result = _fallback_story(
        "A young explorer discovers a hidden city and must save it from a storm.",
        30, "Cinematic storybook", "General audience", "Adventurous"
    )
    validate_story(result, 30)
    assert len(result["scenes"]) == 30
    assert result["scenes"][-1]["title"].startswith("Chapter 30")
