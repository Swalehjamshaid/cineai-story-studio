import unittest
from cineai.story import validate_story

class StoryValidationTests(unittest.TestCase):
    def test_valid_story(self):
        data = {"title":"Test","scenes":[{"title":"One","description":"Desc","visual_prompt":"Visual","narration":"Voice"}]}
        validate_story(data, 1)

    def test_reject_wrong_scene_count(self):
        with self.assertRaises(ValueError):
            validate_story({"title":"Test","scenes":[]}, 1)

    def test_reject_missing_scene_field(self):
        with self.assertRaises(ValueError):
            validate_story({"title":"Test","scenes":[{"title":"One"}]}, 1)

if __name__ == "__main__":
    unittest.main()
