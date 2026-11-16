"""Candidate recipes indexed by passive tree version and selected skill."""


def gem(name, level=1, quality=0):
    return {"id": "Metadata/Items/Gems/SkillGem" + name, "level": level, "quality": quality}


TWISTER = "TwisterPlayer"

PROFILES = {
    ("0_5", TWISTER): {
        "main_gem": gem("Twister")["id"],
        "seeds": (
            {"id": "barrage_frenzy", "edits": (
                ("add_group", (gem("Barrage", 18, 20), gem("PerpetualCharge"))),
                ("add_group", (gem("CombatFrenzy", 18),)),
            )},
            {"id": "direct_physical", "edits": (
                ("replace_support", "Twister", "DeliberationSupport", gem("BrutalitySupportThree")),
            )},
            {"id": "frost_wall_verglas", "edits": (
                ("add_group", (gem("FrostWall", 18, 20), gem("GlacierSupport"))),
                ("replace_support", "Twister", "DeliberationSupport", gem("VerglasSupport")),
            )},
        ),
        "refinements": (
            {"id": "scale_barrage_with_physical", "stat_min": ("BarrageRepeats", 1), "edits": (
                ("replace_support", "Twister", "DeliberationSupport", gem("BrutalitySupportThree")),
            )},
            {"id": "raise_barrage_level", "stat_min": ("BarrageRepeats", 1), "edits": (
                ("replace_active", "Barrage", gem("Barrage", 20, 20)),
            )},
            {"id": "lower_frost_wall_requirement", "warning": "Intelligence requirement of Frost Wall", "edits": (
                ("replace_active", "FrostWall", gem("FrostWall", 8, 20)),
            )},
        ),
        "conditional_controls": (
            {"id": "without_barrage", "stat_min": ("BarrageRepeats", 1), "group": "Barrage",
             "runtime_checks": (
                 "Measure Barrage readiness and cooldown in the encounter.",
                 "Measure Frenzy generation, retention and charges consumed by Barrage.",
                 "Measure Twister hits on the same target after Whirlwind setup.",
             )},
        ),
    },
}
