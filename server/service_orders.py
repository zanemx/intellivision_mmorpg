"""One outstanding service per hero. The caller locks the hero for the transaction.

Keep the original lakeside_orders table so existing realms retain Reed's receipts.
"""
from quest_dialogue import menu_field


def dialogue(title, lines, confirm=None):
    kind = "O" if confirm else "A"
    body = "".join(menu_field(line) for line in lines).ljust(60)
    choices = menu_field(confirm) + menu_field("Leave") if confirm else " " * 40
    return kind + menu_field(title) + body + choices


def begin(db, cid, service):
    revision, = db.execute("""
        INSERT INTO lakeside_orders(character_id,npc_id) VALUES (%s,%s)
        ON CONFLICT (character_id) DO UPDATE SET revision=DEFAULT,npc_id=excluded.npc_id,
            selection=NULL,receipt=NULL RETURNING revision""", (cid, service)).fetchone()
    return revision


def current(db, cid, service):
    return db.execute("""SELECT revision,selection,receipt FROM lakeside_orders
                         WHERE character_id=%s AND npc_id=%s""", (cid, service)).fetchone()


def remember(db, cid, selected, receipt=None):
    db.execute("UPDATE lakeside_orders SET selection=%s,receipt=%s WHERE character_id=%s",
               (selected, receipt, cid))


def clear(db, cid):
    db.execute("DELETE FROM lakeside_orders WHERE character_id=%s", (cid,))
