-- Reviewed against the local 0_5 tree, skill data and calculation engine.
local twister = {
	candidate_ascendancies = {
		{ class = "Huntress", ascendancy = "Amazon", reason = "Spear accuracy scales critical chance and added physical damage." },
		{ class = "Mercenary", ascendancy = "Gemling Legionnaire", reason = "Advanced Thaumaturgy adds quality effects to Barrage, Twister and Frost Wall." },
	},
	interactions = {
		{
			id = "whirlwind",
			components = { "Twister", "Whirling Slash", "Whirlwind Lance" },
			config = { "whirlwindStages" },
			check = "Compare zero and three Whirlwind stages. Check setup time and projectile hits in play.",
			sources = { "Data/Skills/act_dex.lua", "Modules/ConfigOptions.lua" },
		},
		{
			id = "barrage_frenzy",
			components = { "Barrage", "Advanced Thaumaturgy", "Perpetual Charge", "Combat Frenzy" },
			config = { "useFrenzyCharges", "overrideFrenzyCharges" },
			check = "Verify opening charge generation, source-by-source chance to retain charges and Barrage repeats. Check the 100% threshold before assuming charges are never removed.",
			sources = { "Data/Skills/act_dex.lua", "Modules/CalcOffence.lua", "Modules/CalcSetup.lua" },
		},
		{
			id = "ice_crystal",
			components = { "Frost Wall", "Glacier", "Verglas" },
			check = "Read IceCrystalLife with Frost Wall selected. Verify the cold damage from destroying a crystal, with and without Glacier. The Twister snapshot does not reproduce the destruction event.",
			sources = { "Data/Skills/sup_int.lua", "Modules/CalcOffence.lua" },
		},
		{
			id = "elemental_ground_and_trinity",
			components = { "The Taming", "Trinity" },
			config = { "twisterFire", "twisterCold", "twisterLightning", "configResonanceCount" },
			check = "Test The Taming with explicit ground settings. Check Spirit availability, which element leads on alternating hits and how much Resonance stays active during the encounter.",
			sources = { "Data/Uniques/ring.lua", "Data/Skills/act_int.lua", "Modules/ConfigOptions.lua" },
		},
	},
}

local entangle = {
	candidate_ascendancies = {
		{ class = "Witch", ascendancy = "Abyssal Lich", reason = "Soulless Form supports mana regeneration and Eternal Life protects life while Energy Shield remains." },
	},
	candidates = {
		{ id = "physical", scaling = { "Physical spell levels", "Brutality", "Energy Shield and mana regeneration" },
			check = "Use an opening snapshot to check continuous Entangle casting and resistance thresholds." },
		{ id = "critical_added_damage", scaling = { "Physical spell levels", "Critical chance and bonus", "Physical damage as extra elemental and chaos damage" },
			check = "Replace Brutality and Controlled Destruction when testing added damage and critical scaling. Check gem costs, resistance and reservation after equipment changes." },
	},
	interactions = {
		{ id = "wet_and_overgrown_plants", components = { "Entangle", "Thunderstorm", "Branching Fissures II", "Accelerated Growth II" },
			check = "Thunderstorm wets and overgrows plants. Entangle's enemy vine limit increases from three to six when wet. Verify actual overlapping vines and explosion frequency in play.",
			sources = { "Data/Skills/act_str.lua", "Data/Skills/sup_int.lua" } },
		{ id = "blindside", components = { "Accelerated Growth II", "Thrashing Vines", "Blindside" },
			config = { "conditionEnemyBlinded" },
			check = "Compare Thrashing Vines with and without the blind from Entangle's overgrowth explosion. Check actual blind uptime separately.",
			sources = { "Data/Skills/sup_int.lua", "Data/Skills/sup_dex.lua" } },
		{ id = "conditional_scaling", components = { "Nightscale", "Execute III", "Pain Attunement", "Atziri's Communion" },
			config = { "conditionCritRecently", "conditionEnemyLowLife", "conditionEnemyShocked", "conditionShockEffect" },
			check = "Isolate the recent-critical-hit mana condition and the enemy-low-life damage condition. Check life reservation before assuming Pain Attunement.",
			sources = { "Data/Uniques/gloves.lua", "Data/Skills/sup_str.lua", "Data/Skills/sup_int.lua" } },
		{ id = "optional_trigger_and_copy", components = { "Trickster's Shard", "Cast on Critical", "Detonate Dead" },
			check = "Check the mimic release condition, or reservation, critical hit cadence and corpse availability for Detonate Dead. Measure each contribution before adding it to rotation damage.",
			sources = { "Data/Skills/other.lua", "Data/Skills/sup_int.lua" } },
	},
}

local profiles = { ["0_5"] = { TwisterPlayer = twister, EntanglePlayer = entangle, ThrashingVinesPlayer = entangle } }
local mechanics = { }

function mechanics.get(treeVersion, skillId)
	return profiles[treeVersion] and profiles[treeVersion][skillId]
end

local function preservationStat(effect, useAltQuality)
	local grantedEffect = effect.grantedEffect
	local statSet = grantedEffect.statSets[1]
	local stats = calcLib.buildSkillInstanceStats(effect, grantedEffect, statSet, useAltQuality)
	return stats["charge_skip_consume_chance_%"] or 0
end

local function hasSupport(skill, supportId)
	for _, effect in ipairs(skill.effectList) do
		if effect.grantedEffect.id == supportId then
			return true
		end
	end
	return false
end

local function barrageEvidence(skill, useAltQuality)
	local effect = skill.activeEffect
	local supports = { }
	for _, support in ipairs(skill.effectList) do
		if support ~= effect and support.grantedEffect.id == "SupportPerpetualChargePlayer" then
			supports[support.grantedEffect.name] = preservationStat(support, useAltQuality)
		end
	end
	return {
		effective_quality = effect.quality,
		quality_preservation_pct = preservationStat(effect, useAltQuality),
		observed_support_preservation_pct = supports,
	}
end

local function observeTwister(build)
	local env = build.calcsTab.mainEnv
	local input = build.configTab.input
	local evidence = {
		whirlwind_stage_setting = input.whirlwindStages or 0,
		trinity_resonance_setting = input.configResonanceCount or 0,
		elemental_ground_settings = {
			fire = input.twisterFire == true, cold = input.twisterCold == true,
			lightning = input.twisterLightning == true,
		},
		frost_wall_glacier_linked = false,
		verglas_linked = hasSupport(env.player.mainSkill, "SupportVerglasPlayer"),
		trinity_enabled = false,
		requires_verification = { "total_charge_preservation_and_rotation", "crystal_destruction_and_verglas",
			"ground_and_trinity_uptime", "projectile_hits_per_use" },
	}
	for _, skill in ipairs(env.player.activeSkillList) do
		local effect = skill.activeEffect
		if not effect.statSet.skillFlags.disable then
			if effect.grantedEffect.id == "BarragePlayer" then
				evidence.barrage = barrageEvidence(skill, env.useAltGemQualityStats)
			elseif effect.grantedEffect.id == "FrostWallPlayer" then
				evidence.frost_wall_glacier_linked = evidence.frost_wall_glacier_linked or hasSupport(skill, "SupportGlacierPlayer")
			elseif effect.grantedEffect.id == "TrinityPlayer" then
				evidence.trinity_enabled = true
			end
		end
	end
	return evidence
end

local function observeEntangle(build)
	local input = build.configTab.input
	local evidence = {
		enemy_blinded_configured = input.conditionEnemyBlinded == true,
		enemy_shocked_configured = input.conditionEnemyShocked == true,
		configured_shock_effect = input.conditionEnemyShocked and input.conditionShockEffect or nil,
		enemy_low_life_configured = input.conditionEnemyLowLife == true,
		recent_critical_hit_configured = input.conditionCritRecently == true,
		requires_verification = { "overgrowth_explosion_frequency", "overlapping_fissure_and_vine_hits",
			"blind_and_shock_uptime", "tricksters_shard_copy_output", "cast_on_critical_trigger_frequency",
			"rotation_mana_sustain" },
	}
	for _, skill in ipairs(build.calcsTab.mainEnv.player.activeSkillList) do
		local effect = skill.activeEffect
		if not effect.statSet.skillFlags.disable then
			if effect.grantedEffect.id == "EntanglePlayer" then
				evidence.entangle_accelerated_growth_ii_linked = hasSupport(skill, "SupportExplosiveGrowthPlayerTwo")
			elseif effect.grantedEffect.id == "ThrashingVinesPlayer" then
				evidence.thrashing_vines_blindside_linked = hasSupport(skill, "SupportBlindsidePlayer")
			elseif effect.grantedEffect.id == "ThunderstormPlayer" then
				evidence.thunderstorm_enabled = true
			end
		end
	end
	return evidence
end

local observers = { [twister] = observeTwister, [entangle] = observeEntangle }

function mechanics.observe(build)
	local selected = build.calcsTab.mainEnv.player.mainSkill
	local profile = selected and mechanics.get(build.spec.treeVersion, selected.activeEffect.grantedEffect.id)
	local observe = profile and observers[profile]
	return observe and observe(build)
end

return mechanics
