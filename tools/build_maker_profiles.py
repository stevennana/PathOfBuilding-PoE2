"""Candidate recipes indexed by passive tree version and selected skill."""


def gem(name, level=1, quality=0):
    return {"id": "Metadata/Items/Gems/SkillGem" + name, "level": level, "quality": quality}


TWISTER = "TwisterPlayer"
ENTANGLE = "EntanglePlayer"

PROFILES = {
    ("0_5", TWISTER): {
        "active_gem": gem("Twister")["id"],
        "metrics": {"Twister": "CombinedDPS"},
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
            {"id": "without_barrage", "stat_min": ("BarrageRepeats", 1),
             "edits": (("remove_group", "Barrage"),),
             "runtime_checks": (
                 "Measure Barrage readiness and cooldown in the encounter.",
                 "Measure Frenzy generation, retention and charges consumed by Barrage.",
                 "Measure Twister hits on the same target after Whirlwind setup.",
             )},
        ),
    },
    ("0_5", ENTANGLE): {
        "active_gem": gem("Entangle")["id"],
        "metrics": {"Fissures": "CombinedDPS", "Vines": "AverageDamage"},
        "seeds": (
            {"id": "considered_casting", "edits": (
                ("replace_support", "Entangle", "EfficiencySupportTwo", gem("ConsideredCastingSupport")),
            )},
            {"id": "concentrated_area", "edits": (
                ("replace_support", "Entangle", "HeftSupport", gem("ConcentratedAreaSupport")),
            )},
            {"id": "critical_damage", "edits": (
                ("replace_support", "Entangle", "HeftSupport", gem("IncreasedCriticalDamageSupport")),
            )},
        ),
        "refinements": (
            {"id": "reduce_mana_cost_with_area_scaling", "mana_balance_below": 0, "edits": (
                ("replace_support", "Entangle", "HeftSupport", gem("ConcentratedAreaSupport")),
            )},
            {"id": "restore_efficiency_with_spell_scaling", "mana_balance_below": 0, "edits": (
                ("replace_support", "Entangle", "HeftSupport", gem("EfficiencySupportTwo")),
            )},
        ),
        "conditional_controls": (
            {"id": "without_concentrated_area", "edits": (
                ("replace_support", "Entangle", "ConcentratedAreaSupport", gem("HeftSupport")),
            ),
             "runtime_checks": (
                 "Measure fissure and vine overlap and target coverage with and without Concentrated Area.",
                 "Measure Thunderstorm wetting and overgrowth uptime and damage across the full plant rotation.",
                 "Measure the mana balance of the full rotation with ancillary skills included.",
             )},
        ),
    },
}
