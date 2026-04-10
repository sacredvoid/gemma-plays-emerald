"""Minimal Pokemon Emerald (USA 1.0) RAM reader.

Offsets are sourced from the pret/pokeemerald disassembly. They target the
USA 1.0 ROM and must be re-verified if you use a different region or revision.
If a field comes back as obvious garbage on first run, the ROM mismatch is the
likely cause.

For V1 we keep the extracted state small on purpose: map, player position,
party level/HP. Species name decoding requires XORing the encrypted substructs
with a key derived from personality value + OT ID, which we defer until the
agent actually needs species knowledge to make decisions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from harness.mgba_bridge import MGBABridge


# --- IWRAM pointers (Emerald USA 1.0) ----------------------------------------
SAVE_BLOCK1_PTR_ADDR = 0x03005D8C  # gSaveBlock1Ptr
SAVE_BLOCK2_PTR_ADDR = 0x03005D90  # gSaveBlock2Ptr

# --- Offsets inside *gSaveBlock1 --------------------------------------------
SB1_POS_X_OFFSET = 0x0000   # s16 coords.x
SB1_POS_Y_OFFSET = 0x0002   # s16 coords.y
SB1_MAP_GROUP_OFFSET = 0x0004  # u8
SB1_MAP_NUM_OFFSET = 0x0005    # u8

# --- Party -------------------------------------------------------------------
PARTY_COUNT_ADDR = 0x020244E9  # u8 gPlayerPartyCount
PARTY_DATA_ADDR = 0x020244EC   # 6 * 100 bytes gPlayerParty[]
PARTY_SLOT_SIZE = 100

# Offsets inside a battle-form Pokemon struct (after encrypted block):
PMON_LEVEL_OFFSET = 0x54     # u8
PMON_HP_OFFSET = 0x56        # u16 current HP
PMON_MAX_HP_OFFSET = 0x58    # u16 max HP


@dataclass
class PartyMon:
    slot: int
    level: int
    hp: int
    max_hp: int


@dataclass
class GameState:
    map_group: int
    map_num: int
    player_x: int
    player_y: int
    party_count: int
    party: list[PartyMon] = field(default_factory=list)
    save_block_ready: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "map": {
                "group": self.map_group,
                "num": self.map_num,
                "x": self.player_x,
                "y": self.player_y,
            },
            "party_count": self.party_count,
            "party": [
                {
                    "slot": m.slot,
                    "level": m.level,
                    "hp": m.hp,
                    "max_hp": m.max_hp,
                }
                for m in self.party
            ],
            "save_block_ready": self.save_block_ready,
        }


def _s16(value: int) -> int:
    return value - 0x10000 if value >= 0x8000 else value


async def read_state(bridge: MGBABridge) -> GameState:
    sb1 = await bridge.read_u32(SAVE_BLOCK1_PTR_ADDR)

    # Before the title screen finishes initializing, the save block pointer is
    # zero or nonsense. Treat that as "not ready" so the agent still has a
    # valid observation to reason about ("press start" territory).
    if sb1 == 0 or sb1 < 0x02000000 or sb1 >= 0x04000000:
        return GameState(
            map_group=0,
            map_num=0,
            player_x=0,
            player_y=0,
            party_count=0,
            save_block_ready=False,
        )

    player_x = _s16(await bridge.read_u16(sb1 + SB1_POS_X_OFFSET))
    player_y = _s16(await bridge.read_u16(sb1 + SB1_POS_Y_OFFSET))
    map_group = await bridge.read_u8(sb1 + SB1_MAP_GROUP_OFFSET)
    map_num = await bridge.read_u8(sb1 + SB1_MAP_NUM_OFFSET)

    party_count = await bridge.read_u8(PARTY_COUNT_ADDR)
    party: list[PartyMon] = []
    if 0 < party_count <= 6:
        for slot in range(party_count):
            base = PARTY_DATA_ADDR + slot * PARTY_SLOT_SIZE
            # One round trip per mon, six bytes covering level/mail/hp/max_hp.
            chunk = await bridge.read_bytes(base + PMON_LEVEL_OFFSET, 6)
            level = chunk[0]
            # chunk[1] is mail id, not useful here
            hp = int.from_bytes(chunk[2:4], "little")
            max_hp = int.from_bytes(chunk[4:6], "little")
            party.append(
                PartyMon(slot=slot, level=level, hp=hp, max_hp=max_hp)
            )

    return GameState(
        map_group=map_group,
        map_num=map_num,
        player_x=player_x,
        player_y=player_y,
        party_count=party_count,
        party=party,
        save_block_ready=True,
    )
