"""The new player tutorial, played through the requests the cartridge makes."""
import os
import textwrap
import unittest
from unittest.mock import patch

import psycopg

from quest_dialogue import choice_key
import test_realm
from test_realm import greeted, server
import tutorial
from world_data.initialization import initialize_world

CLASSES = ("warrior", "priest", "mage")


class LessonContentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = initialize_world()
        cls.lessons = {key: quest for key, quest in cls.world.quests.items() if quest.tutorial}

    def test_every_action_is_taught_once_and_named_in_the_journal(self):
        taught = [obj.action for quest in self.lessons.values() for obj in quest.objectives if obj.type == "practice"]
        self.assertCountEqual(taught, tutorial.ACTIONS)
        for label in tutorial.ACTIONS.values():
            self.assertLessEqual(len(textwrap.wrap(label, 20)), 2, label)

    def test_a_third_line_that_starts_and_ends_blank_never_splits_a_lesson(self):
        # The cartridge joins such a page to the next one, as it does for rewards.
        for dialogue in self.world.dialogue.values():
            if dialogue.quest_id in self.lessons:
                for section in (dialogue.offer, dialogue.active, dialogue.turn_in, dialogue.completed):
                    for lines in (section.lines, *section.class_lines.values()):
                        self.assertTrue(all(line.strip() == line for line in lines), dialogue.id)

    def test_lessons_and_five_rats_reach_level_two(self):
        early = sum(quest.rewards.experience for quest in self.lessons.values() if quest.requirements.min_level == 1)
        self.assertGreaterEqual(early + self.world.quests["cellar_rats"].rewards.experience + 5 * 50, 400)


@unittest.skipUnless(os.getenv("PARALELLIA_TEST_DATABASE") == "1", "requires disposable database")
class TutorialTest(unittest.TestCase):
    def setUp(self):
        test_realm.QuestAndRecoveryTest.setUp(self)  # A schema of its own.
        self.enterContext(patch.dict(os.environ, INTV_NIGHT_SECONDS="0"))
        self.post, _ = self.enterContext(server())
        self.db = self.enterContext(psycopg.connect(os.environ["INTV_DATABASE_URL"], autocommit=True))

    def hero(self, name, hero_class=0):
        token = self.post("players")
        self.post(f"characters/0/0/{hero_class}/0/{name}", token)
        self.post("play/1", token)
        return token

    def stand(self, area, x, y):
        self.db.execute("UPDATE player_positions SET x=%s,y=%s,area_id=%s", (8 * x, 8 * y, area))

    def notice(self, token, name):
        area, = self.db.execute("SELECT area_id FROM player_positions").fetchone()
        text = self.post(f"discovery/{area}/0?h={name}", token)[13:33].decode().strip()
        greeted(self.db)
        return text

    def read(self, token, at, key, accept=False):
        """Every page the cartridge would show for one conversation."""
        if accept:
            self.assertIn(b"O", self.read(token, at, key)[-121:-120])  # The offer comes first.
        q, text = "?q=" + choice_key(key), b""
        for page in range(20):
            reply = self.post((f"accept/{at}" if accept and not page else f"talk/{at}/{page}") + q, token)
            text += reply
            if reply[:1] != b"M":
                self.assertIn(reply[:1], (b"O", b"A"), reply)
                return text
        self.fail("endless dialogue")

    def pick(self, menu, label):
        """The selector of the menu line holding `label`."""
        self.assertEqual(menu[:1], b"C", menu)
        for line in range(3):
            if label in menu[21 + 20 * line:41 + 20 * line]:
                return menu[81 + 12 * line:93 + 12 * line].decode()
        self.fail(f"{label} not in {menu}")

    def screen(self, token, *parts):
        return self.post("screen/" + "/".join(map(str, parts)), token).decode()

    def bag_slot(self, item):
        items = [key for key, in self.db.execute("SELECT item_id FROM character_inventory ORDER BY item_id")]
        return items.index(item)

    def progress(self, quest):
        done, = self.db.execute("SELECT completed FROM character_quests WHERE quest_id=%s", (quest,)).fetchone()
        return done

    def swing(self, token, name, area, x, y, direction, extra=""):
        serial, = self.db.execute("SELECT attack_serial FROM characters").fetchone()
        self.db.execute("UPDATE characters SET attack_ready=0")
        return self.post(f"play/{area}/{8*x}/{8*y}?fight=1&order=1&h={name}&s={serial}&d={direction}{extra}", token)

    def tour(self, hero_class):
        post, db, name = self.post, self.db, ("WARRY", "PRIEY", "MAGEY")[hero_class]
        token = self.hero(name, hero_class)
        self.assertEqual(self.notice(token, name), "TALK TO VALE: SEE !")
        vale, elder, branst, wren = "1/10/5", "3/8/4", "12/9/5", "10/10/3"

        # Lesson 1: the journal, hero and map keys.
        self.stand(1, 10, 6)
        self.assertIn(b"Skip training", post(f"talk/{vale}/0?menu=1", token))
        self.assertIn(b"Welcome, recruit!", self.read(token, vale, "training_basics"))
        self.assertIn(b"KEY 1: your JOURNAL.", self.read(token, vale, "training_basics", accept=True))
        self.assertEqual(post(f"talk/{vale}/0?menu=1", token)[:1], b"M")  # Under way: no menu in between.
        entry = post("journal/0", token)[2:12].decode()
        page = post(f"quest/{entry}/0", token)
        self.assertEqual(page[:1], b"M")
        self.assertIn(b"Done!", b"".join(post(f"quest/{entry}/{n}", token) for n in range(3)))
        self.assertEqual(self.notice(token, name), "LESSON: 1 OF 3 DONE")
        self.screen(token, 0, 0, 0)
        self.assertEqual(self.notice(token, name), "LESSON: 2 OF 3 DONE")
        self.screen(token, 0, 1, 0)  # Another page of the same screen counts once.
        self.assertEqual(self.notice(token, name), "")
        self.screen(token, 15, 0, 31)
        self.assertEqual(self.notice(token, name), "DONE! TALK TO VALE")
        self.assertIn(b"Recruit's Cap", self.read(token, vale, "training_basics"))
        self.assertTrue(self.progress("training_basics"))

        # Lesson 2: the bag. A potion at full health teaches the step and is kept.
        self.read(token, vale, "pack_and_gear", accept=True)
        self.screen(token, 10, 0, 0)
        self.assertIn("EQUIPPED", self.screen(token, 5, self.bag_slot("recruits_cap"), 0))
        self.assertIn("HEALTH IS FULL", self.screen(token, 11, self.bag_slot("health_potion"), 0))
        self.bag_slot("health_potion")
        self.read(token, vale, "pack_and_gear")
        self.assertTrue(self.progress("pack_and_gear"))

        # Lesson 3: a dummy, and the second stance.
        how_to = self.read(token, vale, "gate_trial", accept=True)
        self.assertIn(f"You are a {CLASSES[hero_class].upper()}".encode(), how_to)
        self.stand(1, 8, 2)
        db.execute("DELETE FROM training_dummies")
        for stance in (1, 0, 0):
            self.assertEqual(self.swing(token, name, 1, 8, 2, 3, f"&t={stance}")[10:11], b"6")
        self.stand(1, 10, 6)
        self.assertIn(b"3 x Straw Bundle", self.read(token, vale, "gate_trial"))
        self.read(token, vale, "meet_the_elder", accept=True)
        self.stand(1, 9, 1)
        self.assertEqual(post("cross/1/72/0/3", token), b"OK")

        # The village: the Elder, a Home and a sale.
        self.stand(3, 9, 4)
        self.read(token, elder, "meet_the_elder")
        self.assertIn(b"KEY 3, RETURN HOME,", self.read(token, elder, "a_warm_bed", accept=True))
        together = self.read(token, elder, "stronger_together")
        for word in (b"TANK", b"HEALER", b"DAMAGE", CLASSES[hero_class].upper().encode()):
            self.assertIn(word, together)
        self.read(token, elder, "stronger_together", accept=True)
        self.screen(token, 6, 0, 0)
        post("say/0", token)
        self.assertEqual(self.notice(token, name), "DONE! TALK TO ELDER")
        self.read(token, elder, "stronger_together")
        self.stand(12, 9, 6)
        home = self.pick(post(f"talk/{branst}/0?menu=1", token), b"Set as Home")
        post(f"talk/{branst}/0?q={home}", token)
        self.assertIn(b"Welcome home!", post(f"accept/{branst}?q={home}", token))
        sell = self.pick(post(f"talk/{branst}/0?menu=1", token), b"Sell goods")
        straw = None
        for page in range(3):
            goods = post(f"talk/{branst}/{page}?q={sell}", token)
            if b"Straw" in goods:
                straw = self.pick(goods, b"Straw")
                break
        post(f"talk/{branst}/0?q={straw}&qty=3", token)
        self.assertIn(b"+15c", post(f"accept/{branst}?q={straw}&qty=3", token))
        self.read(token, branst, "a_warm_bed")
        self.assertTrue(self.progress("a_warm_bed"))

        # The market: buy one thing with the coin earned so far.
        self.read(token, branst, "market_day", accept=True)
        self.stand(10, 10, 4)
        menu = post(f"talk/{wren}/0?menu=1", token)
        self.assertIn(b"? Market Day", menu)
        wares = post(f"talk/{wren}/0?q={self.pick(menu, b'Browse wares')}", token)
        potion = self.pick(wares, b"Health Potion")
        post(f"talk/{wren}/0?q={potion}", token)
        self.assertIn(b"Thank you!", post(f"accept/{wren}?q={potion}", token))
        self.assertIn(b"50c / 30 XP", self.read(token, wren, "market_day"))
        self.assertNotIn(b"Market Day", post(f"talk/{wren}/0?menu=1", token))  # Only her wares again.

        # Rats lift the hero to level 2 and unlock Branst's last lesson.
        self.stand(12, 9, 6)
        self.assertNotIn(b"New Tricks", post(f"talk/{branst}/0?menu=1", token))
        copper, xp = db.execute("SELECT copper,experience FROM characters").fetchone()
        self.assertGreaterEqual(copper, 32)  # The trainer's price.
        db.execute("UPDATE characters SET experience=experience+%s", (5 * 50 + 20,))
        self.assertEqual(db.execute("SELECT level FROM characters").fetchone(), (2,))
        self.assertEqual(self.notice(token, name), "QUEST: BRANST")
        self.read(token, branst, "new_tricks", accept=True)
        self.assertIn("LEARNED!", self.screen(token, 8, 1, 0))
        trainer, x, y = db_trainer(hero_class)
        self.stand(11, x, y + 1)
        teach = self.pick(post(f"talk/{trainer}/0?menu=1", token), b"Learn new moves")
        self.assertIn(b"You learned", post(f"accept/{trainer}?q={teach}", token))
        slot, = db.execute("SELECT slot FROM character_moves ORDER BY slot DESC").fetchone()
        db.execute("UPDATE characters SET energy=100")
        self.stand(13, 10, 8)
        self.post("play/13?fight=1&order=1&h=" + name, token)
        db.execute("""UPDATE forest_wolves SET health=0, next_step=extract(epoch from now())+300 WHERE area_id=13""")
        db.execute("""UPDATE forest_wolves SET health=1, x=10, y=6 WHERE ctid=(SELECT ctid FROM forest_wolves
                      WHERE area_id=13 LIMIT 1)""")
        self.swing(token, name, 13, 10, 8, 1, f"&u={slot + 1}")
        self.assertEqual(self.notice(token, name), "DONE! TALK TO BRANST")
        self.stand(12, 9, 6)
        self.assertIn(b"100c / 60 XP".replace(b"100c", b"1s"), self.read(token, branst, "new_tricks"))
        self.assertEqual(post("journal/0", token), b"L0")

    def test_a_warrior_plays_every_lesson(self):
        self.tour(0)

    def test_a_priest_plays_every_lesson(self):
        self.tour(1)

    def test_a_mage_plays_every_lesson(self):
        self.tour(2)

    def test_skipping_opens_the_gate_without_rewards(self):
        token = self.hero("VET")
        self.stand(1, 10, 6)
        skip = self.pick(self.post("talk/1/10/5/0?menu=1", token), b"Skip training")
        self.assertIn(b"no lesson rewards.", self.post(f"talk/1/10/5/0?q={skip}", token))
        self.assertEqual(self.db.execute("SELECT count(*) FROM quest_first_completions").fetchone(), (0,))
        for _ in range(2):  # A retried confirmation repeats the answer.
            self.assertIn(b"north gate is open.", self.post(f"accept/1/10/5?q={skip}", token))
        self.assertEqual(self.db.execute("SELECT copper,experience FROM characters").fetchone(), (0, 0))
        self.assertEqual(self.db.execute("""SELECT kind,count(*) FROM analytics_events
            WHERE kind IN ('quest_accept','quest_complete','tutorial_skip') GROUP BY kind""").fetchall(),
                         [("tutorial_skip", 1)])
        self.assertNotIn(b"Skip training", self.post("talk/1/10/5/0?menu=1", token))
        self.stand(1, 9, 1)
        self.assertEqual(self.post("cross/1/72/0/3", token), b"OK")
        self.stand(3, 9, 4)
        self.assertIn(b"The Wolf Problem", self.post("talk/3/8/4/0?menu=1", token))
        self.assertNotIn(b"Warm Bed", self.post("talk/3/8/4/0?menu=1", token))

    def test_steps_taken_before_a_lesson_count_when_they_cannot_be_repeated(self):
        self.hero("EARLY")
        cid, = self.db.execute("UPDATE characters SET home_map_id='copper_bell_inn' RETURNING character_id").fetchone()
        self.db.execute("INSERT INTO character_talents VALUES (%s,'sharp_edge',1)", (cid,))
        self.db.execute("INSERT INTO character_moves(character_id,move_id,slot) VALUES (%s,'power_strike',0)", (cid,))
        world = initialize_world()
        self.assertEqual(tutorial.already_done(self.db, world, cid, world.quests["a_warm_bed"]), {"practice/set_home": 1})
        self.assertEqual(tutorial.already_done(self.db, world, cid, world.quests["new_tricks"]),
                         {"practice/spend_talent": 1})  # Power Strike came with the hero.


def db_trainer(hero_class):
    npc = next(n for n in initialize_world().npcs.values() if n.trainer_class == CLASSES[hero_class])
    return f"11/{npc.position.x}/{npc.position.y}", npc.position.x, npc.position.y


if __name__ == "__main__":
    unittest.main()
