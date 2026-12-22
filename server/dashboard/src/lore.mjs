// Opening pages in tools/story.py, followed by the places, people and quest
// accounts in world/{maps,npcs,dialogue,quests}. Keep the ending open.
export const tales = [
  {
    id: "moth", title: "The moth between worlds", place: "Earth and Lelia",
    quote: "Only the moth still carries messages between the Realm of the Real and Lelia.",
    voice: "The opening story",
    paragraphs: [
      "A letter can still travel from Earth to the land of dragons. It has just one possible messenger. A moth makes the crossing, and very few people on Earth even know there is another world to reach.",
      "Paralellia lies alongside our world. Most people who know of it simply call it Lelia. Earth, seen from the other side, is the Realm of the Real.",
      "The dragons, fairies and creatures of every land’s old tales once lived on Earth. Together they are called the lorefolk. As the Age of Reason took hold on Earth, doubt drove them away. They fled to Lelia, where there was room for them all and magic still held sway.",
      "The lorefolk survived their flight. Now one of the kingdoms of their refuge is close to falling.",
    ],
  },
  {
    id: "finkeep", title: "The last stand", place: "Kingdom of the Crimson Forest",
    quote: "Finkeep Castle is the last stand.", voice: "The opening story",
    paragraphs: [
      "The wizard Crowvel has taken the south of the Kingdom of the Crimson Forest. Finkeep Castle still holds. The village stands to its north, and the ground immediately south of the castle is where its newest defenders train.",
      "A moat cuts through the Training Grounds. By day a drawbridge spans the water. At night the bridge lifts, and anyone still on it finds themselves back on the bank. On the far side of the north gate, the road divides around a courtyard fountain before joining again on the way to the village.",
      "Finkeep needs adventurers. Its first demand of a new arrival is surprisingly small. Walk up to Drillmaster Vale and break one of the straw dummies.",
    ],
  },
  {
    id: "vale", title: "Vale’s recruits", place: "Training Grounds",
    quote: "Fine work. The north gate is open to you. Welcome to Finkeep.", voice: "Drillmaster Vale",
    paragraphs: [
      "Humans favored by fate, sturdy dwarves of the mountains and graceful elves of the forest all come to Vale’s yard. Some are tough, others quick or wise. Every one of them faces the same Gate Trial. When the dummy falls, Vale opens both leaves of the gate for that recruit and sends word to the Village Elder by way of the recruit in person.",
      "Beyond the Village Market is the Trainers Hall. A warrior learns to close the distance and take the front line. A mage can strike down a lane from several paces away. A priest can send a bolt along that same lane to heal a companion.",
      "Three adventurers can join forces in a company. Blue marks the leader, red the second adventurer and white the third. The Elder has work for as many as will take the north road.",
    ],
  },
  {
    id: "village", title: "A hearth in the village", place: "The Copper Bell Inn",
    quote: "Vale sent you? Welcome, recruit!", voice: "The Village Elder",
    paragraphs: [
      "Look for the copper bell above the inn door. Branst, the innkeeper, stands in the middle aisle. He buys what travelers bring back from the road. Stairs in the southeast corner lead down to the basement.",
      "A hero can name the inn as home. Once the fighting has stopped, a living traveler can return there from far away. The choice holds through every chapter of a hero’s life, until another inn takes its place.",
      "East of the village, Smith Garra and Armorer Hale keep the stalls on either side of Herbalist Wren. Even when the forge is cold and the armor stall is bare, Wren has potions for health and energy. The price of either is a silver piece. A hundred copper make one silver, and a hundred silver make one gold.",
    ],
  },
  {
    id: "forest", title: "Bells in Wolf Forest", place: "The north road",
    quote: "Hear those bells? The flock’s out!", voice: "Bash",
    paragraphs: [
      "When wolves came down the north road, even gathering firewood became dangerous. Two wolves waited near the woodcutters. The Elder asked for help getting the cutters home. Dry wood by every hearth was the measure of their safe return.",
      "Bash had already lost a ewe. He kept the sheep penned until dusk while a hunter went into Wolf Forest after eight wolves. When it was safe to let the flock out again, Bash could hear their bells.",
      "Beyond the forest entrance, copper lies in the rock and honeyweed grows among the trees. The northern trail runs to Pine Hollow. The western one enters Briarwood. Both wind toward the same den in the northwest. A third path runs east to water.",
    ],
  },
  {
    id: "bell", title: "The first copper bell", place: "The old mine road",
    quote: "That bell calls our miners home at dusk.", voice: "The Village Elder",
    paragraphs: [
      "The copper crew was waiting at the gate. Six wolves had taken to prowling the old mine road, and the carts could go no farther. Bash found help to open the way. Before long, the sound of hammers came from the mine again.",
      "Getting the copper back proved just as hard. Four wolves followed the loaded carts at dusk. When the trail was clear and the carts finally rolled home, the smith set aside a share of the pay for the adventurer who had seen them through.",
      "Some of that copper went into a bell for the gate. The Elder wanted to know how it sounded when the mold broke. Across the village road, Bash had the answer. The mold had held true. The note was high and clear enough, the Elder reckoned, to reach the forest gates.",
    ],
  },
  {
    id: "lake", title: "The lake is mending", place: "Grobers Lake",
    quote: "Two Yellow Perch! The lake is mending.", voice: "Bash",
    paragraphs: [
      "At Grobers Lake, Fisherman Reed points out the reeds where yellow perch gather. Look for gold scales crossed by dark stripes. Reed asks for six in his tally, but Bash needs to see only two to take heart. The perch are back.",
      "Reed teaches newcomers to fish and keeps bait and a fine pole in his tackle shop. Across the lake, Fishmonger Tull sells a used rod and buys the day’s catch. A Grobers Wolf twice the size of its forest kin prowls the shore.",
      "Mud minnows and reed darters are common. Lake trout and silver pike share the water with moonfin char. Rarest of all is the gilded sturgeon. Even the little pool in Finkeep’s courtyard and the moat below the gate reward a patient cast.",
      "When the Elder puts the supper pot on, Reed sends three yellow perch back to the village. By the end of the errand, the smell of fish stew tells you where they went.",
    ],
  },
  {
    id: "fenris", title: "The gold wolf", place: "Fenris Den",
    quote: "First quiet night we’ve had in weeks.", voice: "Bash",
    paragraphs: [
      "The surveyors who went out to the Forgotten Ruins found old maps. Eight wolves haunted the path home. The crew made it back safely, and the maps now hang in the village hall.",
      "Bash had a different trail to clear. A dozen wolves were following the expedition’s packhorses. Once the way was open, the packs were tied and the company set out at dawn. The horses made it over the ridge. On the way home something followed them.",
      "It was Fenris. His gold coat sets him apart from every other wolf in the forest. Bash offered two silver to the hunter who would go north into Pine Hollow, turn west and face him in his den.",
      "The hunt won the herd a night of unbroken sleep. Only Fenris can leave a hunter the prized Fenris Claw. The den never stays empty for long.",
    ],
  },
  {
    id: "angel", title: "The Angel of Rest", place: "The graveyard",
    quote: "Rise, and walk in the light again.", voice: "The Angel of Rest",
    paragraphs: [
      "West of the village, the living can walk straight through the place where the Angel of Rest stands. Only the dead can see her.",
      "A fallen hero’s body lies where the last blow landed. The spirit wakes in the graveyard. A spirit can walk back through a pack of wolves without drawing a single bite. Touching the body brings the hero back to life at half strength.",
      "The Angel offers another way. She can restore a hero there in the graveyard, far from the body, with the same measure of life. From there, the road leads back to the village.",
      "There are other returns in Lelia. Every ten levels another chapter opens. Heroes can revisit an earlier chapter and find the equipment, provisions and talents they left there. They meet only the travelers sharing that chapter. At Finkeep, the call for adventurers still stands.",
    ],
  },
];
