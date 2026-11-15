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

local profiles = { ["0_5"] = { TwisterPlayer = twister } }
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

function mechanics.observe(build)
	local env = build.calcsTab.mainEnv
	local skillId = env.player.mainSkill.activeEffect.grantedEffect.id
	if not mechanics.get(build.spec.treeVersion, skillId) then
		return
	end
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

return mechanics
