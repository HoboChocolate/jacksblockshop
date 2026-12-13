"""Tests for the parts of Jack's Block Shop that do not need a window open.

Run them with:   python3 -m unittest discover -s tests
"""

import array
import os
import struct
import sys
import tempfile
import unittest
import wave
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from blockshop import controller, cube, mcexport, music, pngio  # noqa: E402
from blockshop.model import (  # noqa: E402
    FACES,
    GRID,
    Block,
    Face,
    History,
    box_cells,
    line_cells,
    safe_name,
    shade,
)


class TestFace(unittest.TestCase):
    def test_starts_see_through(self):
        face = Face()
        self.assertTrue(face.is_blank())
        self.assertEqual(len(face.pixels), GRID * GRID)

    def test_set_reports_real_changes(self):
        face = Face()
        self.assertTrue(face.set(3, 4, "#ff0000"))
        self.assertFalse(face.set(3, 4, "#ff0000"))
        self.assertEqual(face.get(3, 4), "#ff0000")

    def test_rows_are_independent(self):
        face = Face()
        face.set(0, 1, "#00ff00")
        self.assertIsNone(face.get(1, 0))

    def test_flood_fill_stops_at_edges(self):
        face = Face()
        for y in range(GRID):
            face.set(8, y, "#000000")
        changed = face.flood_fill(0, 0, "#ff0000")
        self.assertEqual(changed, 8 * GRID)
        self.assertEqual(face.get(9, 0), None)

    def test_copy_is_a_real_copy(self):
        face = Face()
        twin = face.copy()
        twin.set(0, 0, "#123456")
        self.assertIsNone(face.get(0, 0))


class TestBlock(unittest.TestCase):
    def test_save_and_load_round_trip(self):
        block = Block("test_block")
        block.face("up").fill_all("#abcdef")
        block.face("down").set(5, 5, "#010203")
        block.attributes["display_name"] = "Test Block"
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "b.json")
        block.save(path)
        again = Block.load(path)
        self.assertEqual(again.name, "test_block")
        self.assertEqual(again.face("up").get(0, 0), "#abcdef")
        self.assertEqual(again.face("down").get(5, 5), "#010203")
        self.assertEqual(again.attributes["display_name"], "Test Block")

    def test_bad_colours_are_dropped(self):
        data = Block("x").to_dict()
        data["faces"]["up"][0][0] = "not a colour"
        self.assertIsNone(Block.from_dict(data).face("up").get(0, 0))


class TestHistory(unittest.TestCase):
    def test_undo_and_redo(self):
        block = Block()
        history = History(block)
        block.face("up").set(1, 1, "#ff0000")
        self.assertTrue(history.record(block))
        self.assertTrue(history.undo(block))
        self.assertIsNone(block.face("up").get(1, 1))
        self.assertTrue(history.redo(block))
        self.assertEqual(block.face("up").get(1, 1), "#ff0000")

    def test_nothing_to_undo(self):
        block = Block()
        history = History(block)
        self.assertFalse(history.record(block))
        self.assertFalse(history.undo(block))

    def test_a_new_change_clears_the_redo_pile(self):
        block = Block()
        history = History(block)
        block.face("up").set(0, 0, "#111111")
        history.record(block)
        history.undo(block)
        block.face("up").set(2, 2, "#222222")
        history.record(block)
        self.assertFalse(history.can_redo)


class TestHelpers(unittest.TestCase):
    def test_safe_name(self):
        self.assertEqual(safe_name("Jack's Cool Block!"), "jacks_cool_block")
        self.assertEqual(safe_name("   "), "block")
        self.assertEqual(safe_name("a--b"), "a_b")

    def test_shade_darkens(self):
        self.assertEqual(shade("#808080", 0.5), "#404040")
        self.assertEqual(shade("#ffffff", 1.0), "#ffffff")

    def test_line_cells(self):
        self.assertEqual(line_cells((0, 0), (0, 3)),
                         [(0, 0), (0, 1), (0, 2), (0, 3)])
        diagonal = line_cells((0, 0), (3, 3))
        self.assertEqual(diagonal[0], (0, 0))
        self.assertEqual(diagonal[-1], (3, 3))
        self.assertEqual(len(line_cells((5, 5), (5, 5))), 1)

    def test_box_cells(self):
        outline = box_cells((0, 0), (2, 2))
        self.assertEqual(len(outline), 8)        # a ring, middle left out
        self.assertNotIn((1, 1), outline)
        solid = box_cells((0, 0), (2, 2), solid=True)
        self.assertEqual(len(solid), 9)
        self.assertIn((1, 1), solid)


class TestPng(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()

    def test_round_trip_keeps_every_pixel(self):
        face = Face()
        for y in range(GRID):
            for x in range(GRID):
                face.set(x, y, None if (x + y) % 7 == 0
                         else "#%02x%02x80" % (x * 16, y * 16))
        path = os.path.join(self.folder, "a.png")
        pngio.write_face(path, face)
        self.assertEqual(pngio.read_face(path).pixels, face.pixels)

    def test_reads_every_filter_type(self):
        width = height = 4
        rows = [[(x * 37 + y * 11 + c * 53) % 256
                 for x in range(width) for c in range(3)] for y in range(height)]
        expected = [(rows[y][x * 3], rows[y][x * 3 + 1], rows[y][x * 3 + 2], 255)
                    for y in range(height) for x in range(width)]
        for filter_type in range(5):
            path = os.path.join(self.folder, "f%d.png" % filter_type)
            with open(path, "wb") as handle:
                handle.write(self._encode(filter_type, width, height, rows))
            self.assertEqual(pngio.read_rgba(path)[2], expected,
                             "filter %d decoded wrongly" % filter_type)

    @staticmethod
    def _encode(filter_type, width, height, rows):
        raw = bytearray()
        previous = [0] * (width * 3)
        for row in rows:
            raw.append(filter_type)
            line = []
            for i, value in enumerate(row):
                left = row[i - 3] if i >= 3 else 0
                up = previous[i]
                upleft = previous[i - 3] if i >= 3 else 0
                if filter_type == 0:
                    guess = 0
                elif filter_type == 1:
                    guess = left
                elif filter_type == 2:
                    guess = up
                elif filter_type == 3:
                    guess = (left + up) >> 1
                else:
                    p = left + up - upleft
                    pa, pb, pc = abs(p - left), abs(p - up), abs(p - upleft)
                    guess = left if (pa <= pb and pa <= pc) else (up if pb <= pc else upleft)
                line.append((value - guess) & 0xFF)
            raw.extend(line)
            previous = list(row)
        header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
        return (pngio.PNG_MAGIC
                + pngio._chunk(b"IHDR", header)
                + pngio._chunk(b"IDAT", zlib.compress(bytes(raw)))
                + pngio._chunk(b"IEND", b""))

    def test_animated_strip_reads_first_frame_only(self):
        # a 16x32 picture: red frame on top, blue frame underneath
        rows = []
        for y in range(32):
            colour = (255, 0, 0, 255) if y < 16 else (0, 0, 255, 255)
            rows.append(bytes(bytearray(colour * 16)))
        path = os.path.join(self.folder, "anim.png")
        with open(path, "wb") as handle:
            handle.write(pngio.encode_rgba(16, 32, rows))
        face = pngio.read_face(path)
        self.assertTrue(all(p == "#ff0000" for p in face.pixels))

    def test_rejects_rubbish(self):
        path = os.path.join(self.folder, "no.png")
        with open(path, "wb") as handle:
            handle.write(b"this is not a picture")
        with self.assertRaises(pngio.PngError):
            pngio.read_rgba(path)


class TestCube(unittest.TestCase):
    def test_never_more_than_three_sides(self):
        for yaw in range(0, 360, 5):
            for pitch in (-89, -40, 0, 40, 89):
                self.assertLessEqual(len(cube.visible_faces(yaw, pitch)), 3)
                self.assertGreaterEqual(len(cube.visible_faces(yaw, pitch)), 1)

    def test_default_view_shows_top_front_right(self):
        self.assertEqual(
            sorted(cube.visible_faces(cube.DEFAULT_YAW, cube.DEFAULT_PITCH)),
            sorted(["up", "north", "east"]),
        )

    def test_quad_counts(self):
        block = Block()
        for key in FACES:
            block.face(key).fill_all("#ffffff")
        unmerged = cube.project_quads(block, cube.DEFAULT_YAW, cube.DEFAULT_PITCH,
                                      100, 150, 150, merge=False)
        self.assertEqual(len(unmerged), 3 * GRID * GRID)
        # A solid face is one rectangle, so three faces are three shapes.
        merged = cube.project_quads(block, cube.DEFAULT_YAW, cube.DEFAULT_PITCH,
                                    100, 150, 150)
        self.assertEqual(len(merged), 3)
        coarse = cube.project_quads(block, cube.DEFAULT_YAW, cube.DEFAULT_PITCH,
                                    100, 150, 150, step=4, merge=False)
        self.assertEqual(len(coarse), 3 * 16)

    def test_merge_covers_every_painted_pixel_exactly_once(self):
        face = Face()
        pattern = [None, "#ff0000", "#00ff00", "#0000ff", "#ff0000"]
        for y in range(GRID):
            for x in range(GRID):
                face.set(x, y, pattern[(x * 3 + y * 5) % len(pattern)])
        painted = {}
        for col, row, width, height, colour in cube.merge_rects(face):
            self.assertTrue(width >= 1 and height >= 1)
            for r in range(row, row + height):
                for c in range(col, col + width):
                    self.assertNotIn((c, r), painted)   # no overlaps
                    painted[(c, r)] = colour
        for y in range(GRID):
            for x in range(GRID):
                self.assertEqual(painted.get((x, y)), face.get(x, y))

    def test_merging_does_not_change_the_area_drawn(self):
        block = Block()
        for key in FACES:
            for y in range(GRID):
                for x in range(GRID):
                    block.face(key).set(x, y, None if (x + y) % 7 == 0
                                        else "#%02x%02x40" % (x // 3 * 48, y // 3 * 48))

        def area(quads):
            total = 0.0
            for coords, _colour in quads:
                xs, ys = coords[0::2], coords[1::2]
                shoelace = 0.0
                for i in range(4):
                    j = (i + 1) % 4
                    shoelace += xs[i] * ys[j] - xs[j] * ys[i]
                total += abs(shoelace) / 2.0
            return total

        for yaw, pitch in ((cube.DEFAULT_YAW, cube.DEFAULT_PITCH), (0, 0), (47, -33)):
            merged = cube.project_quads(block, yaw, pitch, 100, 150, 150)
            plain = cube.project_quads(block, yaw, pitch, 100, 150, 150, merge=False)
            self.assertAlmostEqual(area(merged), area(plain), places=6)
            self.assertLess(len(merged), len(plain))

    def test_see_through_pixels_are_skipped(self):
        self.assertEqual(
            cube.project_quads(Block(), cube.DEFAULT_YAW, cube.DEFAULT_PITCH,
                               100, 150, 150), []
        )

    def test_every_quad_has_four_corners(self):
        block = Block()
        block.face("up").fill_all("#ff0000")
        for coords, _colour in cube.project_quads(block, 0, 89, 100, 150, 150):
            self.assertEqual(len(coords), 8)


class TestMusic(unittest.TestCase):
    """The synthesis only. Playing needs a sound card, so it is left alone."""

    def test_clip_is_the_length_asked_for(self):
        clip = music.generate(2.0, seed=1)
        self.assertEqual(len(clip), int(2.0 * music.RATE))

    def test_same_seed_same_music(self):
        self.assertEqual(music.generate(2.0, seed=42), music.generate(2.0, seed=42))
        self.assertNotEqual(music.generate(2.0, seed=42), music.generate(2.0, seed=43))

    def test_never_clips_and_stays_quiet(self):
        clip = music.generate(3.0, seed=7)
        peak = max(abs(v) for v in clip)
        self.assertLess(peak, 32767)                 # no hard clipping
        self.assertGreater(peak, 2000)               # but not silence either

    def test_fades_in_and_out_so_clips_can_follow_each_other(self):
        clip = music.generate(3.0, seed=9)
        edge = int(0.01 * music.RATE)
        middle = len(clip) // 2
        loudest_middle = max(abs(v) for v in clip[middle:middle + edge * 4]) or 1
        self.assertLess(max(abs(v) for v in clip[:edge]), loudest_middle)
        self.assertLess(max(abs(v) for v in clip[-edge:]), loudest_middle)

    def test_wav_round_trip(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "clip.wav")
        clip = music.generate(1.0, seed=3)
        music.write_wav(path, clip)
        with wave.open(path, "rb") as handle:
            self.assertEqual(handle.getnchannels(), 1)
            self.assertEqual(handle.getsampwidth(), 2)
            self.assertEqual(handle.getframerate(), music.RATE)
            self.assertEqual(handle.getnframes(), len(clip))

    def test_preference_round_trip(self):
        path = os.path.join(tempfile.mkdtemp(), "music.json")
        self.assertFalse(music.load_preference(path))   # nothing saved yet
        self.assertTrue(music.save_preference(True, path))
        self.assertTrue(music.load_preference(path))
        music.save_preference(False, path)
        self.assertFalse(music.load_preference(path))

    def test_broken_settings_file_does_not_raise(self):
        path = os.path.join(tempfile.mkdtemp(), "music.json")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("{not json")
        self.assertFalse(music.load_preference(path))

    def test_volume_setting_round_trip(self):
        path = os.path.join(tempfile.mkdtemp(), "music.json")
        self.assertEqual(music.load_volume(path), music.DEFAULT_VOLUME)
        music.save_preference(True, path, volume=0.25)
        self.assertEqual(music.load_volume(path), 0.25)
        music.save_preference(False, path)        # switch only: volume stays
        self.assertEqual(music.load_volume(path), 0.25)
        self.assertFalse(music.load_preference(path))

    def test_volume_is_clamped_and_survives_rubbish(self):
        path = os.path.join(tempfile.mkdtemp(), "music.json")
        music.save_preference(True, path, volume=9.0)
        self.assertEqual(music.load_volume(path), 1.0)
        music.save_preference(True, path, volume=-3.0)
        self.assertEqual(music.load_volume(path), 0.0)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write('{"volume": "loud"}')
        self.assertEqual(music.load_volume(path), music.DEFAULT_VOLUME)

    def test_scaling_a_clip_keeps_its_shape(self):
        folder = tempfile.mkdtemp()
        loud = os.path.join(folder, "loud.wav")
        soft = os.path.join(folder, "soft.wav")
        clip = music.generate(1.0, seed=2)
        music.write_wav(loud, clip)
        music.scale_wav(loud, soft, 0.25)
        with wave.open(soft, "rb") as handle:
            self.assertEqual(handle.getnframes(), len(clip))
            self.assertEqual(handle.getframerate(), music.RATE)
            quiet = array.array("h")
            quiet.frombytes(handle.readframes(handle.getnframes()))
        self.assertAlmostEqual(max(abs(v) for v in quiet) / max(abs(v) for v in clip),
                               0.25, places=2)

    def test_volume_is_clamped_on_the_player_too(self):
        player = music.Music(cache_dir=tempfile.mkdtemp(), volume=4.0)
        self.assertEqual(player.volume, 1.0)
        player.set_volume(-1.0)
        self.assertEqual(player.volume, 0.0)
        player.set_volume(0.4)
        self.assertAlmostEqual(player.volume, 0.4)

    def test_clips_render_at_a_fixed_level_not_the_playback_volume(self):
        # Volume is applied when a clip is played, not when it is made, so
        # changing it never means rendering anything again. The soft limiter
        # and the fades pull the final peak below the figure asked for, so
        # what matters is that it lands near the ceiling and tracks the
        # reference, not that it hits it exactly.
        loud = max(abs(v) for v in music.generate(8.0, seed=6))
        self.assertGreater(loud / 32767, 0.5)
        self.assertLessEqual(loud / 32767, 0.93)      # tanh ceiling
        half = max(abs(v) for v in music.generate(8.0, seed=6, peak=music.REFERENCE_PEAK / 2))
        self.assertLess(half, loud)

    def test_player_lookup_is_a_pair_or_nothing(self):
        found = music.find_player()
        if found is not None:
            program, args = found
            self.assertTrue(os.path.isabs(program))
            self.assertIsInstance(args, tuple)

    def test_switching_off_when_never_started_is_harmless(self):
        player = music.Music(cache_dir=tempfile.mkdtemp())
        self.assertFalse(player.is_playing())
        player.stop()
        self.assertFalse(player.is_playing())


class TestExport(unittest.TestCase):
    def setUp(self):
        self.block = Block("test_block")
        for key in FACES:
            self.block.face(key).fill_all("#102030")
        self.block.face("up").set(0, 0, None)
        self.folder = tempfile.mkdtemp()

    def test_pack_has_everything_minecraft_needs(self):
        path = os.path.join(self.folder, "pack.zip")
        mcexport.build_resource_pack(self.block, path, target_block="white_wool")
        with zipfile.ZipFile(path) as pack:
            names = pack.namelist()
        self.assertIn("pack.mcmeta", names)
        self.assertIn("assets/minecraft/models/block/white_wool.json", names)
        for key in FACES:
            self.assertIn(
                "assets/minecraft/textures/block/jackcraft_test_block_%s.png" % key,
                names,
            )

    def test_model_points_at_all_six_textures(self):
        model = mcexport.build_model_json("test_block")
        self.assertEqual(model["parent"], "minecraft:block/cube")
        for key in FACES:
            self.assertEqual(model["textures"][key],
                             "minecraft:block/jackcraft_test_block_%s" % key)
        self.assertIn("particle", model["textures"])

    def test_see_through_asks_for_translucency(self):
        model = mcexport.build_model_json("test_block", translucent=True)
        self.assertTrue(model["textures"]["up"]["force_translucent"])

    def test_empty_squares_get_filled_in(self):
        path = os.path.join(self.folder, "pack.zip")
        mcexport.build_resource_pack(self.block, path, fill_color="#ffffff")
        with zipfile.ZipFile(path) as pack:
            data = pack.read(
                "assets/minecraft/textures/block/jackcraft_test_block_up.png")
        out = os.path.join(self.folder, "up.png")
        with open(out, "wb") as handle:
            handle.write(data)
        self.assertEqual(pngio.read_face(out).get(0, 0), "#ffffff")

    def test_unknown_target_is_refused(self):
        with self.assertRaises(ValueError):
            mcexport.build_resource_pack(self.block,
                                         os.path.join(self.folder, "x.zip"),
                                         target_block="grass_block")

    def test_pack_can_be_reopened_later(self):
        path = os.path.join(self.folder, "pack.zip")
        mcexport.build_resource_pack(self.block, path)
        with zipfile.ZipFile(path) as pack:
            import json
            again = Block.from_dict(json.loads(pack.read("jackcraft_block.json")))
        self.assertEqual(again.name, "test_block")


class TestController(unittest.TestCase):
    def test_button_press_and_release(self):
        state = controller.PadState(controller.Mapping())
        pressed, released = state.handle([("button", 0, 1)])
        self.assertEqual(pressed, ["paint"])
        self.assertTrue(state.holding("paint"))
        _pressed, released = state.handle([("button", 0, 0)])
        self.assertEqual(released, ["paint"])
        self.assertFalse(state.holding("paint"))

    def test_stick_moves_then_repeats(self):
        state = controller.PadState(controller.Mapping())
        state.handle([("axis", 0, 1.0)])
        self.assertEqual(state.step(now=0.0), (1, 0))
        self.assertEqual(state.step(now=0.05), (0, 0))   # too soon
        self.assertEqual(state.step(now=0.30), (1, 0))

    def test_small_stick_wobble_is_ignored(self):
        state = controller.PadState(controller.Mapping())
        state.handle([("axis", 0, 0.1)])
        self.assertEqual(state.step(now=0.0), (0, 0))

    def test_dpad_as_buttons_also_moves(self):
        state = controller.PadState(controller.Mapping())
        state.handle([("button", 16, 1)])
        self.assertEqual(state.step(now=0.0), (0, -1))

    def test_one_button_keeps_one_job(self):
        mapping = controller.Mapping()
        mapping.assign_button(4, "paint")
        self.assertIsNone(mapping.action_for_button(0))
        self.assertEqual(mapping.action_for_button(4), "paint")

    def test_settings_survive_a_save_and_load(self):
        mapping = controller.Mapping()
        mapping.assign_button(7, "undo")
        path = os.path.join(tempfile.mkdtemp(), "c.json")
        self.assertTrue(mapping.save(path))
        self.assertEqual(controller.Mapping.load(path).action_for_button(7), "undo")

    def test_missing_settings_file_gives_the_defaults(self):
        mapping = controller.Mapping.load("/nowhere/at/all.json")
        self.assertEqual(mapping.action_for_button(0), "paint")

    def test_no_controller_is_not_a_crash(self):
        pad = controller.Controller()
        self.assertEqual(pad.drain(), [])
        self.assertFalse(pad.connected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
