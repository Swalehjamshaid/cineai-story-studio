from pathlib import Path

from cineai.engines.video_output import configure_video_output


class FakeImageSettings5:
    def __init__(self):
        self._media_type = "IMAGE"
        self.file_format = "PNG"
        self.color_mode = "RGBA"
        self.events = []

    @property
    def media_type(self):
        return self._media_type

    @media_type.setter
    def media_type(self, value):
        self.events.append(("media_type", value))
        self._media_type = value
        self.file_format = "FFMPEG" if value == "VIDEO" else "PNG"

    def set_file_format(self, value):
        allowed = {"FFMPEG"} if self.media_type == "VIDEO" else {"PNG", "JPEG"}
        if value not in allowed:
            raise TypeError(f"enum {value!r} not found")
        self.events.append(("file_format", value))
        self.file_format = value


class StrictImageSettings5(FakeImageSettings5):
    @property
    def file_format(self):
        return self._file_format

    @file_format.setter
    def file_format(self, value):
        allowed = {"FFMPEG"} if self._media_type == "VIDEO" else {"PNG", "JPEG"}
        if value not in allowed:
            raise TypeError(f"enum {value!r} not found")
        self._file_format = value
        if hasattr(self, "events"):
            self.events.append(("file_format", value))


class FakeImageSettings4:
    def __init__(self):
        self.file_format = "PNG"
        self.color_mode = "RGBA"


class FakeFFmpeg:
    pass


class FakeRender:
    def __init__(self, image_settings):
        self.image_settings = image_settings
        self.filepath = ""
        self.use_file_extension = False
        self.ffmpeg = FakeFFmpeg()


class FakeScene:
    def __init__(self, image_settings):
        self.render = FakeRender(image_settings)


def _strict_settings():
    settings = StrictImageSettings5()
    settings.events.clear()
    return settings


def test_blender_5_sets_video_media_type_before_ffmpeg_format(tmp_path):
    settings = _strict_settings()
    scene = FakeScene(settings)
    output = tmp_path / "movie.mp4"

    configure_video_output(scene, output)

    assert settings.media_type == "VIDEO"
    assert settings.file_format == "FFMPEG"
    assert settings.events.index(("media_type", "VIDEO")) < settings.events.index(("file_format", "FFMPEG"))
    assert scene.render.filepath == str(output)


def test_video_encoding_settings_are_configured(tmp_path):
    scene = FakeScene(_strict_settings())
    configure_video_output(scene, tmp_path / "movie.mp4")

    assert scene.render.ffmpeg.format == "MPEG4"
    assert scene.render.ffmpeg.codec == "H264"
    assert scene.render.ffmpeg.constant_rate_factor == "MEDIUM"
    assert scene.render.ffmpeg.ffmpeg_preset == "REALTIME"
    assert scene.render.ffmpeg.audio_codec == "AAC"
    assert scene.render.use_file_extension is True
    assert scene.render.image_settings.color_mode == "RGB"


def test_blender_4_compatibility_without_media_type(tmp_path):
    scene = FakeScene(FakeImageSettings4())
    output = tmp_path / "legacy.mp4"

    configure_video_output(scene, output)

    assert scene.render.image_settings.file_format == "FFMPEG"
    assert scene.render.filepath == str(output)
