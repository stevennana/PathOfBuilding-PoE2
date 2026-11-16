-- Reviewed against the local 0_5 tree, skill data and calculation engine.
local twister = {
	id = "twister",
	candidate_ascendancies = {
		{ class = "Huntress", ascendancy = "Amazon", reason = "Spear accuracy scales critical chance and added physical damage." },
		{ class = "Mercenary", ascendancy = "Gemling Legionnaire", reason = "Advanced Thaumaturgy adds quality effects to Barrage, Twister and Frost Wall." },
	},
	interactions = {
		{
			id = "whirlwind",
			observations = { "whirlwind_stage_setting" },
			components = { "Twister", "Whirling Slash", "Whirlwind Lance" },
			config = { "whirlwindStages" },
			check = "Compare zero and three Whirlwind stages. Check setup time and projectile hits in play.",
			sources = { "Data/Skills/act_dex.lua", "Modules/ConfigOptions.lua" },
		},
		{
			id = "barrage_frenzy",
			required_skills = { "BarragePlayer" },
			observations = { "barrage" },
			components = { "Barrage", "Advanced Thaumaturgy", "Perpetual Charge", "Combat Frenzy" },
			config = { "useFrenzyCharges", "overrideFrenzyCharges" },
			check = "Verify opening charge generation, source-by-source chance to retain charges and Barrage repeats. Check the 100% threshold before assuming charges are never removed.",
			sources = { "Data/Skills/act_dex.lua", "Modules/CalcOffence.lua", "Modules/CalcSetup.lua" },
		},
		{
			id = "ice_crystal",
			required_skills = { "FrostWallPlayer" },
			required_supports = { TwisterPlayer = "SupportVerglasPlayer" },
			observations = { "frost_wall_glacier_linked", "verglas_linked", "verglas_extra_cold_pct" },
			components = { "Frost Wall", "Glacier", "Verglas" },
			config = { "verglasDestroyedCrystalLife" },
			check = "Compare an assumed Frost Wall crystal destruction with and without Glacier. Check actual crystal destruction frequency and buff uptime separately.",
			sources = { "Data/Skills/sup_int.lua", "Modules/CalcOffence.lua" },
		},
		{
			id = "elemental_ground_and_trinity",
			required_skills = { "TrinityPlayer" },
			observations = { "trinity_enabled", "trinity_resonance_setting", "elemental_ground_settings", "taming_grants_ground" },
			components = { "The Taming", "Trinity" },
			config = { "twisterFire", "twisterCold", "twisterLightning", "configResonanceCount" },
			check = "Compare The Taming with manual ground flags off. Check Spirit availability, which element leads on alternating hits and how much Resonance stays active during the encounter.",
			sources = { "Data/Uniques/ring.lua", "Data/Skills/act_int.lua", "Modules/ConfigOptions.lua" },
		},
	},
}

local entangle = {
	id = "entangle",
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
			required_skills = { "ThunderstormPlayer" },
			required_supports = { EntanglePlayer = "SupportExplosiveGrowthPlayerTwo" },
			observations = { "thunderstorm_enabled", "entangle_accelerated_growth_ii_linked" },
			check = "Thunderstorm wets and overgrows plants. Entangle's enemy vine limit increases from three to six when wet. Verify actual overlapping vines and explosion frequency in play.",
			sources = { "Data/Skills/act_str.lua", "Data/Skills/sup_int.lua" } },
		{ id = "blindside", components = { "Accelerated Growth II", "Thrashing Vines", "Blindside" },
			required_skills = { "ThunderstormPlayer" },
			required_supports = { EntanglePlayer = "SupportExplosiveGrowthPlayerTwo", ThrashingVinesPlayer = "SupportBlindsidePlayer" },
			observations = { "thrashing_vines_blindside_linked", "enemy_blinded_configured" },
			config = { "conditionEnemyBlinded" },
			check = "Compare Thrashing Vines with and without the blind from Entangle's overgrowth explosion. Check actual blind uptime separately.",
			sources = { "Data/Skills/sup_int.lua", "Data/Skills/sup_dex.lua" } },
		{ id = "conditional_scaling", components = { "Nightscale", "Execute III", "Pain Attunement", "Atziri's Communion" },
			config = { "conditionCritRecently", "conditionEnemyLowLife", "conditionEnemyShocked", "conditionShockEffect" },
			check = "Isolate the recent-critical-hit mana condition and the enemy-low-life damage condition. Check life reservation before assuming Pain Attunement.",
			sources = { "Data/Uniques/gloves.lua", "Data/Skills/sup_str.lua", "Data/Skills/sup_int.lua" } },
		{ id = "tricksters_shard", components = { "Entangle", "Trickster's Shard" },
			required_supports = { EntanglePlayer = "SupportTrickstersShardPlayer" },
			check = "Measure mimic output after verifying the release condition.",
			sources = { "Data/Skills/other.lua" } },
		{ id = "cast_on_critical_detonate_dead", components = { "Cast on Critical", "Detonate Dead" },
			required_supports = { DetonateDeadPlayer = "SupportMetaCastOnCritPlayer" },
			check = "Check reservation, critical hit cadence and corpse availability before estimating output.",
			sources = { "Data/Skills/act_int.lua", "Data/Skills/sup_int.lua" } },
	},
}

local hollow = {
	id = "hollow_form",
	candidate_ascendancies = { { class = "Monk", ascendancy = "Martial Artist", reason = "Grants Hollow Focus and Hollow Form." } },
	candidates = {
		{ id = "palm_and_illusion", components = { "Killing Palm", "Lingering Illusion" } },
		{ id = "combo_power_charges", components = { "Shattering Palm", "Culmination II", "Ailith's Chimes", "Charge Profusion II" } },
	},
	interactions = {
		{ id = "hollow_images", required_skills = { "MetaHollowFormPlayer" }, config = { "usePowerCharges", "overridePowerCharges" },
			check = "Check the eligible linked attack's average hit separately from image count, attack overlap and charge consumption.",
			sources = { "Data/Skills/other.lua" } },
		{ id = "hollow_blindside", required_supports = { HollowFocusPlayer = "SupportBlindPlayerTwo",
			WhirlingAssaultPlayer = "SupportBlindsidePlayer" }, config = { "conditionEnemyBlinded" },
			check = "Compare the linked attack with blind off and on. Verify bell and blind uptime separately.",
			sources = { "Data/Skills/other.lua", "Data/Skills/sup_dex.lua" } },
	},
}
local profiles = { ["0_5"] = { TwisterPlayer = twister, EntanglePlayer = entangle, ThrashingVinesPlayer = entangle,
	MetaHollowFormPlayer = hollow, HollowFocusPlayer = hollow } }
local anchorInteractions = {
	["0_5"] = {
		{ id = "taming_twister_ground", item = "The Taming", item_flag = "WindSkillsHaveAllElementalGrounds",
			skills = { "TwisterPlayer" },
			requirements = { "The Taming variant that supplies Ignited, Shocked and Chilled Ground", "Twister in the active weapon set" },
			output = "Three added elemental damage contributions to Twister.",
			check = "Compare the ring with a neutral replacement while manual ground flags are off and Resonance is fixed.",
			sources = { "Data/Uniques/ring.lua", "Modules/CalcOffence.lua" } },
		{ id = "hollow_form_attack", passives = { 1739, 19370 }, skills = { "MetaHollowFormPlayer", "HollowFocusPlayer", "WhirlingAssaultPlayer" },
			requirements = { "Allocated granting passive", "Eligible melee attack inside Hollow Form" },
			output = "Hollow Form executes the linked attack through images. Hollow Focus supplies a separate bell hit.",
			check = "Inspect the linked attack and bell independently. Treat image cadence and charge sustain as runtime checks.",
			sources = { "Data/Skills/other.lua", "Data/Skills/act_int.lua" } },
		{ id = "entangle_blindside", skills = { "EntanglePlayer", "ThrashingVinesPlayer" },
			requirements = { "Thunderstorm", "Entangle with Accelerated Growth II", "Thrashing Vines with Blindside" },
			output = "The overgrowth explosion supplies the blind needed by Blindside.",
			check = "Compare Thrashing Vines at the same encounter with blind off and on.",
			sources = { "Data/Skills/sup_int.lua", "Data/Skills/sup_dex.lua" } },
	},
}
local mechanics = { }

function mechanics.get(treeVersion, skillId)
	return profiles[treeVersion] and profiles[treeVersion][skillId]
end

function mechanics.anchorInteractions(treeVersion, kind, id)
	local results = { }
	for _, interaction in ipairs(anchorInteractions[treeVersion] or { }) do
		if (kind == "item" and interaction.item == id)
			or (kind == "skill" and isValueInArray(interaction.skills, id))
			or (kind == "passive" and isValueInArray(interaction.passives or { }, id)) then
			table.insert(results, interaction)
		end
	end
	return results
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
		observed_gem_preservation_pct = preservationStat(effect, useAltQuality) + (supports["Perpetual Charge"] or 0),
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
		verglas_linked = false,
		verglas_extra_cold_pct = build.calcsTab.mainOutput.VerglasExtraColdPercent,
		taming_grants_ground = false,
		trinity_enabled = false,
		requires_verification = { "total_charge_preservation_and_rotation", "crystal_destruction_and_verglas",
			"ground_and_trinity_uptime", "projectile_hits_per_use" },
	}
	for _, skill in ipairs(env.player.activeSkillList) do
		local effect = skill.activeEffect
		if not effect.statSet.skillFlags.disable then
			if effect.grantedEffect.id == "TwisterPlayer" then
				evidence.verglas_linked = evidence.verglas_linked or hasSupport(skill, "SupportVerglasPlayer")
				evidence.taming_grants_ground = evidence.taming_grants_ground
					or not not skill.skillModList:Flag(skill.skillCfg, "WindSkillsHaveAllElementalGrounds")
			elseif effect.grantedEffect.id == "BarragePlayer" then
				evidence.barrage = barrageEvidence(skill, env.useAltGemQualityStats)
			elseif effect.grantedEffect.id == "FrostWallPlayer" then
				evidence.frost_wall_glacier_linked = evidence.frost_wall_glacier_linked or hasSupport(skill, "SupportGlacierPlayer")
			elseif effect.grantedEffect.id == "TrinityPlayer" then
				evidence.trinity_enabled = true
			end
		end
	end
	if evidence.taming_grants_ground then
		evidence.elemental_ground_settings = { fire = true, cold = true, lightning = true }
	end
	return evidence
end

function mechanics.referenceComponents(build)
	local player = build.calcsTab.mainEnv.player
	local components = { skills = { }, links = { }, equipment = { }, notables = { } }
	for _, skill in ipairs(player.activeSkillList) do
		local effect = skill.activeEffect
		if not effect.statSet.skillFlags.disable then
			local id = effect.grantedEffect.id
			components.skills[id] = effect.grantedEffect.name
			for _, linked in ipairs(skill.effectList) do
				local support = linked.grantedEffect
				if support.support then
					components.links[id .. "/" .. support.id] = support.name
				end
			end
		end
	end
	for slot, item in pairs(player.itemList) do
		local mods = { }
		for _, lines in ipairs({ item.implicitModLines, item.explicitModLines, item.enchantModLines }) do
			for _, mod in ipairs(lines) do
				table.insert(mods, mod.line)
			end
		end
		table.sort(mods)
		components.equipment[slot] = item.name .. "\n" .. table.concat(mods, "\n")
	end
	for id, passive in pairs(build.spec.allocNodes) do
		if passive.type == "Notable" or passive.type == "Keystone" then
			components.notables[tostring(id)] = passive.dn
		end
	end
	return components
end

function mechanics.referenceChanges(reference, candidate)
	local changes = { }
	for kind, before in pairs(reference) do
		local after = candidate[kind]
		local rows = { }
		for key, value in pairs(before) do
			if value ~= after[key] then
				table.insert(rows, { id = key, before = value, after = after[key] })
			end
		end
		for key, value in pairs(after) do
			if not before[key] then
				table.insert(rows, { id = key, after = value })
			end
		end
		table.sort(rows, function(a, b) return a.id < b.id end)
		changes[kind] = rows
	end
	return changes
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
				evidence.entangle_accelerated_growth_ii_linked = evidence.entangle_accelerated_growth_ii_linked
					or hasSupport(skill, "SupportExplosiveGrowthPlayerTwo")
			elseif effect.grantedEffect.id == "ThrashingVinesPlayer" then
				evidence.thrashing_vines_blindside_linked = evidence.thrashing_vines_blindside_linked
					or hasSupport(skill, "SupportBlindsidePlayer")
			elseif effect.grantedEffect.id == "ThunderstormPlayer" then
				evidence.thunderstorm_enabled = true
			end
		end
	end
	return evidence
end

local observers = { [twister] = observeTwister, [entangle] = observeEntangle }

local function verifyInteraction(interaction, activeSkills, input, evidence)
	for _, skillId in ipairs(interaction.required_skills or { }) do
		if not activeSkills[skillId] then
			return { status = "not_applicable", missing = skillId }
		end
	end
	for skillId, supportId in pairs(interaction.required_supports or { }) do
		local linked = false
		for _, skill in ipairs(activeSkills[skillId] or { }) do
			linked = linked or hasSupport(skill, supportId)
		end
		if not linked then
			return { status = "not_applicable", missing = supportId, skill_id = skillId }
		end
	end
	local settings = { }
	for _, key in ipairs(interaction.config or { }) do
		settings[key] = input[key]
	end
	local observed = { }
	for _, key in ipairs(interaction.observations or { }) do
		observed[key] = evidence[key]
	end
	return { status = "runtime_required", configured = settings, pob_observations = observed, check = interaction.check }
end

function mechanics.observe(build, sources)
	local player = build.calcsTab.mainEnv.player
	local version = build.spec.treeVersion
	local selected = player.mainSkill
	local selectedProfile = selected and mechanics.get(version, selected.activeEffect.grantedEffect.id)
	local activeSkills, activeProfiles = { }, { }
	for _, skill in ipairs(player.activeSkillList) do
		local effect = skill.activeEffect
		local id = effect.grantedEffect.id
		if not effect.statSet.skillFlags.disable and sources[id] and sources[id].status == "available" then
			activeSkills[id] = activeSkills[id] or { }
			table.insert(activeSkills[id], skill)
			local profile = mechanics.get(version, id)
			if profile then
				activeProfiles[profile.id] = profile
			end
		end
	end
	local reports = { }
	for id, profile in pairs(activeProfiles) do
		local evidence = observers[profile] and observers[profile](build) or { }
		local interactions = { }
		for _, interaction in ipairs(profile.interactions) do
			interactions[interaction.id] = verifyInteraction(interaction, activeSkills, build.configTab.input, evidence)
		end
		reports[id] = { observations = evidence, interactions = interactions }
	end
	local primary = selectedProfile and reports[selectedProfile.id]
	if not primary then
		local first = next(reports)
		if first and next(reports, first) == nil then
			primary = reports[first]
		end
	end
	return primary and primary.observations, next(reports) and reports or nil
end

return mechanics
