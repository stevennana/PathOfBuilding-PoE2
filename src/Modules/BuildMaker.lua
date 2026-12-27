local json = require("dkjson")
local mechanics = LoadModule("Modules/BuildMakerMechanics")
local feasibility = LoadModule("Modules/BuildMakerFeasibility")
local optimization = LoadModule("Modules/BuildMakerOptimization")
local t_insert = table.insert
local options, combatOptions = { }, { }
local combatSections = { General = true, ["Skill Options"] = true, ["When In Combat"] = true,
	["For Effective DPS"] = true, ["Enemy Stats"] = true }
local section
for _, option in ipairs(require("Modules.ConfigOptions")) do
	section = option.section or section
	if option.var then
		options[option.var] = option
		if combatSections[section] then
			combatOptions[option.var] = option
		end
	end
end

local reportedStats = {
	"CombinedDPS", "TotalDPS", "FullDPS", "Life", "EnergyShield", "Armour", "Evasion",
	"PhysicalMaximumHitTaken", "FireMaximumHitTaken", "ColdMaximumHitTaken",
	"LightningMaximumHitTaken", "ChaosMaximumHitTaken", "FireResist", "ColdResist",
	"Str", "Dex", "Int", "ReqStr", "ReqDex", "ReqInt",
	"LightningResist", "ChaosResist", "Mana", "ManaUnreserved", "ManaCost",
	"ManaPerSecondCost", "ManaRegenRecovery", "NetManaRegen", "ManaLeechGainRate", "ManaLeechGainPerHit",
	"ManaLeechRate", "ManaOnHitRate", "Spirit",
	"Ward", "WardCost", "WardPerSecondCost",
	"SpiritUnreserved", "AverageDamage", "ProjectileCount", "FrenzyCharges", "FrenzyChargesMax",
	"AreaOfEffectRadiusMetres", "AreaOfEffectRadiusSecondaryMetres",
	"RemovableFrenzyCharges", "IceCrystalLife", "HitChance", "CritChance", "CritMultiplier", "LifeUnreserved",
	"IgniteDPS", "BleedDPS", "PoisonDPS", "BarrageRepeats", "BarrageDamageMultiplier", "VerglasExtraColdPercent",
}

local function check(condition, message)
	if not condition then
		error(message, 0)
	end
end

local function isObject(value)
	return type(value) == "table" and value ~= json.null
		and (not getmetatable(value) or getmetatable(value).__jsontype ~= "array")
end

local function isArray(value)
	return type(value) == "table" and value ~= json.null
		and (not getmetatable(value) or getmetatable(value).__jsontype ~= "object")
end

local function integer(value, minimum, maximum)
	return type(value) == "number" and value >= minimum and value <= maximum and value % 1 == 0
end

local function checkFields(object, fields, label)
	check(isObject(object), label .. " must be an object.")
	for key in pairs(object) do
		check(fields[key], label .. " has an unknown field: " .. tostring(key))
	end
end

local function loadBuild(xml)
	if xml then
		local nodes, err = common.xml.ParseXML(xml)
		check(not err and nodes and nodes[1] and nodes[1].elem == "PathOfBuilding2", "Expected PoB2 build XML.")
		local hasBuild
		for _, node in ipairs(nodes[1]) do
			if type(node) == "table" and node.elem == "Build" then
				hasBuild = true
				break
			end
		end
		check(hasBuild, "PoB2 XML is missing the Build section.")
		wipeGlobalCache()
		loadBuildFromXML(xml, "Build Maker")
	else
		newBuild()
	end
	check(main.mode == "BUILD" and build.targetVersion and build.calcsTab and build.calcsTab.mainOutput
		and not launch.promptMsg and not main.popups[1], "PoB could not open the build. Check its game version and XML.")
end

local function applyTree(specification)
	local spec = build.spec
	check(specification.tree_version == nil or specification.tree_version == spec.treeVersion,
		"Expected passive tree version " .. spec.treeVersion .. ".")
	if specification.class == nil and specification.ascendancy == nil and specification.passives == nil then
		return
	end
	check(specification.passives ~= nil, "Specify passives when changing class or ascendancy. Use [] for an empty tree.")
	check(isArray(specification.passives), "passives must be an array of passive node IDs.")
	local classId = spec.curClassId
	if specification.class ~= nil then
		classId = type(specification.class) == "string" and spec.tree.classNameMap[specification.class] or nil
		check(classId ~= nil, "Unknown class: " .. tostring(specification.class))
	end
	local ascendId = classId == spec.curClassId and spec.curAscendClassId or 0
	if specification.ascendancy ~= nil then
		local ascendancy = type(specification.ascendancy) == "string" and spec.tree.ascendNameMap[specification.ascendancy]
		check(specification.ascendancy == "None" or (ascendancy and ascendancy.classId == classId),
			"Unknown ascendancy for this class: " .. tostring(specification.ascendancy))
		ascendId = ascendancy and ascendancy.ascendClassId or 0
	end
	local nodes = { }
	local ascendancyName = spec.tree.classes[classId].classes[ascendId].name
	for _, id in ipairs(specification.passives) do
		local node = integer(id, 1, 65535) and spec.tree.nodes[id] and spec.nodes[id]
		check(node, "Unknown passive node: " .. tostring(id))
		check(not nodes[id], "Duplicate passive node: " .. id)
		check(node.type ~= "ClassStart" and node.type ~= "AscendClassStart" and node.type ~= "Mastery"
			and not node.isMultipleChoiceOption, "Passive requires additional selection or is a start node: " .. id)
		local base = spec.tree.nodes[id]
		check(not node.ascendancyName or node.ascendancyName == ascendancyName
			or (base.options and base.options[ascendancyName]),
			"Passive node belongs to a different ascendancy: " .. id)
		nodes[id] = true
	end
	spec:ImportFromNodeList(nil, classId, ascendId, 0, specification.passives, { }, { }, { })
	for _, id in ipairs(specification.passives) do
		local node = spec.nodes[id]
		local visited = { }
		local connected = node and spec:FindStartFromNode(node, visited)
		for _, seen in ipairs(visited) do
			seen.visited = false
		end
		check(connected, "Passive node is disconnected from the class or ascendancy start: " .. id)
	end
end

local function applyJewels(jewels)
	if jewels == nil then
		return
	end
	check(isObject(jewels), "jewels must be an object keyed by allocated socket node ID.")
	local spec, tab = build.spec, build.itemsTab
	for key, raw in pairs(jewels) do
		local id = tonumber(key)
		local node = id and spec.allocNodes[id]
		local slot = node and tab.sockets[id]
		check(slot and tostring(id) == key, "Unknown or unallocated jewel socket: " .. key)
		if raw == json.null then
			slot:SetSelItemId(0)
		else
			check(type(raw) == "string" and raw:match("%S"), "Expected PoB jewel text for socket " .. key)
			local item = new("Item"):Item(raw)
			check(item.base and tab:IsItemValidForSlot(item, slot.slotName), "Invalid jewel for socket " .. key)
			tab:AddItem(item, true)
			slot:SetSelItemId(item.id)
		end
	end
end

local function findActiveSkill(skillId)
	local picked, pickedGroup, pickedIndex
	for groupIndex, group in ipairs(build.skillsTab.socketGroupList) do
		for index, skill in ipairs(group.displaySkillList or { }) do
			local effect = skill.activeEffect
			if effect.grantedEffect.id == skillId and not effect.statSet.skillFlags.disable then
				check(not picked, "Ambiguous active skill: " .. skillId)
				picked, pickedGroup, pickedIndex = effect, groupIndex, index
			end
		end
	end
	return picked, pickedGroup, pickedIndex
end

local function skillComponents(effect)
	local labels = { }
	for _, statSet in ipairs(effect and effect.statSets or { }) do
		if statSet.label then
			t_insert(labels, statSet.label)
		end
	end
	return labels
end

local function weaponSetCandidates(env, skillId)
	local candidates, groupIndices = { }, { }
	for _, skill in ipairs(env.weaponSetValidationSkillList or env.player.activeSkillList) do
		local group = skill.socketGroup
		if group then
			local index = (groupIndices[group] or 0) + 1
			groupIndices[group] = index
			local effect = skill.activeEffect
			local assigned = env.weaponSet == 1 and group.set1 ~= false
				or env.weaponSet == 2 and group.set2 ~= false
			if group.enabled and assigned and effect.grantedEffect.id == skillId
				and not effect.statSet.skillFlags.disable then
				t_insert(candidates, { effect = effect, group = group, index = index })
			end
		end
	end
	return candidates
end

local function resolveSkill(skillId)
	local env = build.calcsTab.mainEnv
	local groups = build.skillsTab.socketGroupList
	local originalSet, originalGroup = env.weaponSet, groups[env.mainSocketGroup]
	local candidates = weaponSetCandidates(env, skillId)
	local rule, weaponSet = "unique_in_original_weapon_set", originalSet
	if #candidates == 0 then
		weaponSet = 3 - originalSet
		local alternate = env.weaponSetEnvs and env.weaponSetEnvs[weaponSet]
		if not alternate then
			alternate = build.calcsTab.calcs.initEnv(build, "CALCULATOR", { weaponSet = weaponSet,
				mainSocketGroup = env.mainSocketGroup, skipWeaponSetContexts = true })
		end
		candidates = weaponSetCandidates(alternate, skillId)
		rule = "alternate_weapon_set"
	end
	local selected
	for _, candidate in ipairs(candidates) do
		if candidate.group == originalGroup and candidate.index == (originalGroup.mainActiveSkill or 1) then
			selected = candidate
			rule = "saved_main_skill"
			break
		end
	end
	if not selected then
		local inMainGroup = { }
		for _, candidate in ipairs(candidates) do
			if candidate.group == originalGroup then
				t_insert(inMainGroup, candidate)
			end
		end
		if #inMainGroup > 0 then
			candidates = inMainGroup
			rule = "saved_main_group"
		end
		check(#candidates <= 1, "Ambiguous active skill: " .. skillId .. " on weapon set " .. weaponSet)
		selected = candidates[1]
	end
	if selected then
		local groupIndex = isValueInArray(groups, selected.group)
		return selected.effect, groupIndex, selected.index, {
			rule = rule, original_weapon_set = originalSet, evaluated_weapon_set = weaponSet,
			socket_group = groupIndex, active_skill_index = selected.index,
		}
	end
end

local function selectSkill(selection, autoResolve)
	checkFields(selection, { skill_id = true, component = true }, "Skill selection")
	check(type(selection.skill_id) == "string", "Skill selection requires a skill_id.")
	check(selection.component == nil or type(selection.component) == "string", "Skill component must be a stat set label.")
	local resolver = autoResolve and resolveSkill or findActiveSkill
	local picked, pickedGroup, pickedIndex, resolution = resolver(selection.skill_id)
	check(picked, "Missing enabled active skill: " .. selection.skill_id)
	if selection.component then
		local statSetIndex
		for index, statSet in ipairs(picked.grantedEffect.statSets or { }) do
			if statSet.label == selection.component then
				check(not statSetIndex, "Ambiguous skill component: " .. selection.component)
				statSetIndex = index
			end
		end
		check(statSetIndex and picked.srcInstance, "Unknown skill component: " .. selection.component
			.. ". Available components: " .. table.concat(skillComponents(picked.grantedEffect), ", "))
		local gem = picked.srcInstance
		gem.statSet = gem.statSet or { }
		gem.statSetCalcs = gem.statSetCalcs or { }
		gem.statSet[selection.skill_id] = statSetIndex
		gem.statSetCalcs[selection.skill_id] = statSetIndex
	end
	local group = build.skillsTab.socketGroupList[pickedGroup]
	group.mainActiveSkill = pickedIndex
	group.mainActiveSkillCalcs = pickedIndex
	build.mainSocketGroup = pickedGroup
	if resolution and build.skillsTab:GetSocketGroupWeaponSet(group) ~= resolution.evaluated_weapon_set then
		build.itemsTab.activeItemSet.useSecondWeaponSet = resolution.evaluated_weapon_set == 2
	end
	build.buildFlag = true
	runCallback("OnFrame")
	local env = build.calcsTab.mainEnv
	local actual = env.player.mainSkill.activeEffect
	check(actual.grantedEffect.id == selection.skill_id
		and (not selection.component or actual.statSet.statSet.label == selection.component),
		"PoB could not select the requested skill component.")
	if resolution then
		check(env.weaponSet == resolution.evaluated_weapon_set and env.player.mainSkill.socketGroup == group
			and actual.srcInstance == picked.srcInstance and not actual.statSet.skillFlags.disable,
			"PoB could not activate the selected skill source on weapon set " .. resolution.evaluated_weapon_set .. ".")
	end
	return resolution
end

local function applySkills(groups, mainGroup)
	local tab = build.skillsTab
	if groups ~= nil then
		check(isArray(groups) and #groups > 0, "skills must be a non-empty array of gem groups.")
		-- Generated skills are rebuilt by PoB from the active equipment and passives.
		wipeTable(tab.socketGroupList)
		for groupIndex, gems in ipairs(groups) do
			check(isArray(gems) and #gems >= 1 and #gems <= 6, "Each skill group must have one active gem and up to five supports.")
			local group = { enabled = true, label = "", gemList = { }, includeInFullDPS = groupIndex == (mainGroup or 1) }
			local seen = { }
			for index, gem in ipairs(gems) do
				checkFields(gem, { id = true, level = true, quality = true }, "Gem")
				local entry = type(gem.id) == "string" and build.data.gems[gem.id]
				check(entry and entry.grantedEffect and not entry.grantedEffect.hideFromSideBar,
					"Unknown or unavailable gem ID: " .. tostring(gem.id))
				check(not not entry.grantedEffect.support == (index > 1),
					"Group " .. groupIndex .. " must start with an active gem followed by support gems: " .. gem.id)
				check(not seen[gem.id], "Duplicate gem in group " .. groupIndex .. ": " .. gem.id)
				seen[gem.id] = true
				local level = gem.level == nil and entry.naturalMaxLevel or gem.level
				local quality = gem.quality == nil and 0 or gem.quality
				check(integer(level, 1, entry.naturalMaxLevel) and entry.grantedEffect.levels[level],
					"Invalid gem level for " .. gem.id)
				check(integer(quality, 0, 20), "Gem quality must be an integer between 0 and 20: " .. gem.id)
				group.gemList[index] = { gemId = gem.id, level = level, quality = quality, enabled = true, count = 1,
					enableGlobal1 = true, enableGlobal2 = true, corrupted = false, corruptLevel = 0 }
			end
			tab:ProcessSocketGroup(group)
			t_insert(tab.socketGroupList, group)
		end
		tab:SetDisplayGroup(nil)
	end
	if mainGroup ~= nil or groups ~= nil then
		mainGroup = mainGroup == nil and 1 or mainGroup
		check(integer(mainGroup, 1, #tab.socketGroupList), "main_group must refer to an existing skill group.")
		build.mainSocketGroup = mainGroup
	end
end

local function applyEquipment(equipment)
	if equipment == nil then
		return
	end
	check(isObject(equipment), "equipment must be an object keyed by PoB slot name.")
	local tab = build.itemsTab
	for slotName in pairs(equipment) do
		local slot = tab.slots[slotName]
		check(slot and tab.activeItemSet[slotName] and not slot.nodeId, "Unknown equipment slot: " .. slotName)
	end
	for _, slot in ipairs(tab.orderedSlots) do
		local raw = equipment[slot.slotName]
		if raw == json.null then
			slot:SetSelItemId(0)
		elseif raw ~= nil then
			check(type(raw) == "string" and raw:match("%S"), "Expected PoB item text for " .. slot.slotName)
			local item = new("Item"):Item(raw)
			check(item.base, "Unrecognized item base for " .. slot.slotName)
			tab:AddItem(item, true)
			slot:SetSelItemId(item.id)
		end
	end
end

local function validateConfig(config)
	check(isObject(config), "config must be an object keyed by PoB configuration ID.")
	for key, value in pairs(config) do
		local option = options[key]
		check(option, "Unknown configuration option: " .. key)
		local valid = false
		if option.type == "check" then
			valid = type(value) == "boolean"
		elseif option.type == "list" then
			for _, choice in ipairs(option.list) do
				if value == choice.val then
					valid = true
					break
				end
			end
		elseif option.type == "count" or option.type == "countAllowZero" then
			valid = type(value) == "number" and math.abs(value) < math.huge
		end
		check(valid, "Unsupported or invalid configuration value: " .. key)
	end
end

local function applyConfig(config)
	if config == nil then
		return
	end
	validateConfig(config)
	for key, value in pairs(config) do
		check(build.configTab.varControls[key], "Unavailable configuration option: " .. key)
		build.configTab.input[key] = value
	end
	build.configTab:UpdateControls()
end

local function evaluateDestroyedCrystal(skillId)
	local model = { skill_id = skillId, status = "source_missing" }
	local _, groupIndex, skillIndex = findActiveSkill(skillId)
	if not groupIndex then
		return model
	end
	local selectedGroup = build.mainSocketGroup
	local group = build.skillsTab.socketGroupList[groupIndex]
	local activeIndex, activeCalcsIndex = group.mainActiveSkill, group.mainActiveSkillCalcs
	group.mainActiveSkill, group.mainActiveSkillCalcs = skillIndex, skillIndex
	build.mainSocketGroup = groupIndex
	build.buildFlag = true
	runCallback("OnFrame")
	local life = build.calcsTab.mainOutput.IceCrystalLife
	group.mainActiveSkill, group.mainActiveSkillCalcs = activeIndex, activeCalcsIndex
	build.mainSocketGroup = selectedGroup
	if life and life > 0 then
		model.status = "assumed_destroyed"
		model.maximum_life = life
		applyConfig({ verglasDestroyedCrystalLife = life })
	else
		model.status = "source_has_no_crystal_life"
	end
	build.configTab:BuildModList()
	build.buildFlag = true
	runCallback("OnFrame")
	return model
end

local specFields = { level = true, class = true, ascendancy = true, tree_version = true, passives = true,
	skills = true, main_group = true, equipment = true, jewels = true, config = true, selection = true }
local candidateFields = { tree_version = true, passives = true, skills = true, main_group = true,
	equipment = true, jewels = true, selection = true }

local function applySpec(spec)
	checkFields(spec, specFields, "Build specification")
	if spec.level ~= nil then
		check(integer(spec.level, 1, 100), "level must be an integer between 1 and 100.")
		build.characterLevel = spec.level
		build.characterLevelAutoMode = false
	end
	applyTree(spec)
	applySkills(spec.skills, spec.main_group)
	applyEquipment(spec.equipment)
	applyJewels(spec.jewels)
	applyConfig(spec.config)
	build.configTab:BuildModList()
	build.buildFlag = true
	runCallback("OnFrame")
	if spec.selection ~= nil then
		selectSkill(spec.selection)
	end
end

local function validation(spec)
	local calcs = build.calcsTab
	local itemTab = build.itemsTab
	for slotName in pairs(spec.equipment or { }) do
		local item = itemTab.items[itemTab.activeItemSet[slotName].selItemId]
		if spec.equipment[slotName] ~= json.null then
			check(item and itemTab:IsItemValidForSlot(item, slotName), "Item cannot be equipped in " .. slotName .. ".")
		end
	end
	if spec.passives then
		local points, ascendancyPoints = build.spec:CountAllocNodes()
		local extra = calcs.mainOutput.ExtraPoints or 0
		local questPoints = 0
		for _, act in ipairs(build.acts) do
			if act.level <= build.characterLevel then
				questPoints = act.questPoints
			end
		end
		check(points <= build.characterLevel - 1 + questPoints + extra, "Passive allocation exceeds the maximum points for the character level.")
		check(ascendancyPoints <= 8, "Passive allocation exceeds eight ascendancy points.")
	end
	if spec.skills or spec.main_group then
		local group = build.skillsTab.socketGroupList[build.mainSocketGroup]
		local selected = calcs.mainEnv.player.mainSkill
		check(group and selected and selected.socketGroup == group and not selected.activeEffect.statSet.skillFlags.disable,
			(selected and selected.disableReason) or "The selected main skill cannot be used with this equipment and weapon set.")
	end
	local warnings = { }
	for _, warning in ipairs(build.controls.warnings.lines) do
		t_insert(warnings, warning)
	end
	if spec.skills then
		local applied = { }
		for _, skill in ipairs(calcs.mainEnv.player.activeSkillList) do
			for _, effect in ipairs(skill.effectList) do
				if effect.grantedEffect.support and effect.srcInstance then
					applied[effect.srcInstance] = true
				end
			end
		end
		for groupIndex, gems in ipairs(spec.skills) do
			local group = build.skillsTab.socketGroupList[groupIndex]
			for index = 2, #gems do
				check(applied[group.gemList[index]], "Support does not apply in skill group " .. groupIndex .. ": " .. gems[index].id)
			end
		end
	end
	return warnings
end

local function executionModes(skill)
	local modes = { }
	local flags = skill.activeEffect.statSet.skillFlags
	for _, mode in ipairs({ "totem", "trap", "mine", "minion" }) do
		if flags[mode] then
			t_insert(modes, mode)
		end
	end
	if flags.triggered or skill.skillData.triggered then
		t_insert(modes, "triggered")
	end
	if #modes == 0 then
		t_insert(modes, "direct")
	end
	return modes
end

local function snapshot(specification, criteria, objective)
	local warnings = validation(specification)
	local values = build.calcsTab.mainOutput
	local stats = { }
	for _, name in ipairs(reportedStats) do
		local value = values[name]
		if type(value) == "number" and math.abs(value) < math.huge then
			stats[name] = value
		end
	end
	local points, ascendancyPoints = build.spec:CountAllocNodes()
	local env = build.calcsTab.mainEnv
	local selected = env.player.mainSkill
	local effect = selected and selected.activeEffect
	local config = { }
	for key, value in pairs(build.configTab.input) do
		if key == "enemyIsBoss" or value ~= build.configTab:GetDefaultState(key, type(value)) then
			config[key] = value
		end
	end
	local skillSources = optimization.skillSources(build)
	local primaryEvidence, profileEvidence = mechanics.observe(build, skillSources)
	return {
		stats = stats, warnings = warnings, level = build.characterLevel,
		class = build.spec.curClassName, ascendancy = build.spec.curAscendClassName,
		tree_version = build.spec.treeVersion, passive_points = points, ascendancy_points = ascendancyPoints,
		main_skill = selected and selected.activeEffect.grantedEffect.name,
		skill_selection = effect and { skill_id = effect.grantedEffect.id,
			component = effect.statSet.statSet and effect.statSet.statSet.label, effective_level = effect.level,
			execution_modes = executionModes(selected),
			damage_display = selected.skillData.showAverage and "average_hit" or "dps" },
		feasibility = feasibility.assess(stats, warnings, criteria, build.configTab.input.conditionCritRecently),
		config = config,
		enemy_level = env.enemyLevel,
		mechanic_evidence = primaryEvidence,
		mechanic_profiles = profileEvidence,
		skill_sources = skillSources,
		anchor_checks = objective and optimization.checkAnchors(build, objective, skillSources),
	}
end

local function evaluate(arguments)
	checkFields(arguments, { base_xml = true, spec = true, criteria = true }, "Evaluation")
	local criteria = feasibility.criteria(arguments.criteria, checkFields, check)
	local spec = arguments.spec == nil and { } or arguments.spec
	check(arguments.base_xml or arguments.spec ~= nil, "Supply a build specification or an existing build.")
	loadBuild(arguments.base_xml)
	if not arguments.base_xml and type(spec.tree_version) == "string"
		and treeVersions[spec.tree_version] and spec.tree_version ~= build.spec.treeVersion then
		local treeTab = build.treeTab
		treeTab.specList[treeTab.activeSpec] = new("PassiveSpec"):PassiveSpec(build, spec.tree_version)
		treeTab:SetActiveSpec(treeTab.activeSpec)
	end
	applySpec(spec)
	local result = snapshot(spec, criteria)
	result.xml = assert(build:SaveDB("Build Maker"))
	return result
end

local function compare(arguments)
	checkFields(arguments, { base_xml = true, spec = true, candidates = true, criteria = true }, "Comparison")
	local criteria = feasibility.criteria(arguments.criteria, checkFields, check)
	local candidates = arguments.candidates
	check(isArray(candidates) and #candidates >= 1 and #candidates <= 12, "Supply between one and twelve candidates.")
	local baseline = evaluate({ base_xml = arguments.base_xml, spec = arguments.spec, criteria = arguments.criteria })
	local xml = baseline.xml
	baseline.xml = nil
	local results, names = { }, { }
	for index, candidate in ipairs(candidates) do
		checkFields(candidate, { name = true, changes = true }, "Candidate " .. index)
		check(type(candidate.name) == "string" and candidate.name:match("%S") and not names[candidate.name],
			"Give candidate " .. index .. " a unique name.")
		names[candidate.name] = true
		local ok, result = pcall(function()
			checkFields(candidate.changes, candidateFields, "Candidate changes")
			loadBuild(xml)
			applySpec(candidate.changes)
			return snapshot(candidate.changes, criteria)
		end)
		if ok then
			result.delta = { }
			for key, stat in pairs(result.stats) do
				if baseline.stats[key] then
					result.delta[key] = stat - baseline.stats[key]
				end
			end
			result.name = candidate.name
			results[index] = result
		else
			results[index] = { name = candidate.name, error = tostring(result) }
		end
	end
	return { baseline = baseline, candidates = results, xml = xml }
end

local function isEncounterOption(key)
	return key:match("^enemy") or key == "presetBossSkills" or key == "conditionEnemyRareOrUnique"
		or key == "resistancePenalty"
end

local function resetCombatConfig()
	local tab = build.configTab
	for key, option in pairs(combatOptions) do
		local value = option.defaultState
		if option.defaultIndex then
			value = option.list[option.defaultIndex].val
		end
		tab.input[key] = value
		tab.placeholder[key] = option.defaultPlaceholderState
	end
end

local function effectiveCombatConfig(requested)
	local tab, effective = build.configTab, { }
	for key, option in pairs(combatOptions) do
		local value = tab.input[key]
		if option.type == "check" then
			value = value == true
		elseif value == nil or (option.type == "count" and value == 0) then
			value = tab.placeholder[key]
		end
		if requested[key] ~= nil or (value ~= nil and value ~= false) then
			effective[key] = value
		end
	end
	for key in pairs(requested) do
		if not combatOptions[key] then
			effective[key] = tab.input[key]
		end
	end
	return effective
end

local function registerName(entry, names, label)
	local name = entry.name
	check(type(name) == "string" and name:match("%S") and not names[name], label .. " must have a unique non-empty name.")
	names[name] = true
end

local function feasibilityEvidence(criteria, result)
	local warnings = result and result.warnings or copyTable(build.controls.warnings.lines)
	local assessed = result and result.feasibility or feasibility.assess(build.calcsTab.mainOutput, warnings, criteria,
		build.configTab.input.conditionCritRecently)
	return {
		checks = assessed.checks, warnings = warnings, informational_warnings = assessed.informational_warnings,
		weapon_set = build.calcsTab.mainEnv.weaponSet,
		resistance_penalty = build.configTab.input.resistancePenalty or -60,
	}
end

local function compareScenarios(arguments, screenOnly)
	checkFields(arguments, { builds = true, scenarios = true, selection = true, criteria = true, optimization = true,
		resolve_selection = true, audit_feasibility = true }, "Scenario comparison")
	check(arguments.resolve_selection == nil or type(arguments.resolve_selection) == "boolean", "resolve_selection must be a boolean.")
	check(arguments.audit_feasibility == nil or type(arguments.audit_feasibility) == "boolean", "audit_feasibility must be a boolean.")
	local criteria = feasibility.criteria(arguments.criteria, checkFields, check)
	local objective = arguments.optimization
	local selection = arguments.selection
	if objective ~= nil then
		optimization.validate(objective, checkFields, check, isArray)
		if objective.metric == "AverageDamage" or objective.metric == "CombinedDPS" or objective.metric == "TotalDPS" then
			checkFields(selection, { skill_id = true, component = true }, "Damage optimization skill selection")
			check(type(selection.skill_id) == "string" and data.skills[selection.skill_id],
				"Damage optimization requires a known granted skill ID.")
			if selection.component == nil then
				local components = skillComponents(data.skills[selection.skill_id])
				check(#components == 1, "Damage optimization requires an explicit component for this skill. Available components: "
					.. table.concat(components, ", "))
				selection = { skill_id = selection.skill_id, component = components[1] }
			end
		end
	end
	local builds, scenarios = arguments.builds, arguments.scenarios
	if screenOnly then
		check(isArray(builds) and #builds == 1, "Supply one reference build for screening.")
	else
		check(isArray(builds) and #builds >= 2 and #builds <= 6, "Supply between two and six full builds.")
	end
	check(isArray(scenarios) and #scenarios >= 1 and #scenarios <= 6 and #scenarios * #builds <= 24,
		"Supply one to six scenarios and at most 24 total evaluations.")
	local buildNames, scenarioNames = { }, { }
	for index, entry in ipairs(builds) do
		checkFields(entry, { name = true, spec = true, base_xml = true }, "Build " .. index)
		registerName(entry, buildNames, "Build " .. index)
	end
	for index, scenario in ipairs(scenarios) do
		checkFields(scenario, { name = true, config = true, overrides = true, destroyed_crystal_skill_id = true, runtime_checks = true }, "Scenario " .. index)
		registerName(scenario, scenarioNames, "Scenario " .. index)
		validateConfig(scenario.config)
		if scenario.runtime_checks ~= nil then
			check(objective and isArray(scenario.runtime_checks), "runtime_checks requires optimization and a list of pending checks.")
			for _, pending in ipairs(scenario.runtime_checks) do
				check(type(pending) == "string" and pending:match("%S"), "A pending runtime check must be non-empty text.")
			end
		end
		if scenario.destroyed_crystal_skill_id ~= nil then
			check(type(scenario.destroyed_crystal_skill_id) == "string" and data.skills[scenario.destroyed_crystal_skill_id],
				"destroyed_crystal_skill_id must be a granted skill ID.")
			check(scenario.config.verglasDestroyedCrystalLife == nil,
				"Use either destroyed_crystal_skill_id or verglasDestroyedCrystalLife in a scenario.")
		end
		local enemyType = scenario.config.enemyIsBoss
		check(enemyType ~= nil and integer(scenario.config.enemyLevel, 1, data.misc.MaxEnemyLevel),
			"Scenario " .. scenario.name .. " requires explicit enemyIsBoss and enemyLevel.")
		check((enemyType ~= "Pinnacle" and enemyType ~= "Uber") or scenario.config.enemyLevel >= 82,
			"Pinnacle and Uber encounters require enemyLevel of at least 82.")
		if scenario.overrides ~= nil then
			check(isObject(scenario.overrides), "Scenario overrides must be keyed by build name.")
			for name, override in pairs(scenario.overrides) do
				check(buildNames[name], "Unknown scenario build: " .. name)
				checkFields(override, { config = true, note = true }, "Override for " .. name)
				check(override.note == nil or type(override.note) == "string", "Scenario note must be text for " .. name)
				if override.config ~= nil then
					validateConfig(override.config)
					for key in pairs(override.config) do
						check(not isEncounterOption(key) and scenario.config[key] == nil,
							"Build overrides cannot change shared configuration: " .. key)
						check(not scenario.destroyed_crystal_skill_id or key ~= "verglasDestroyedCrystalLife",
							"Build overrides cannot replace derived crystal life.")
					end
					check(next(override.config) == nil or (override.note and override.note:match("%S")),
						"Build-specific configuration requires an assumption note for " .. name)
				end
			end
		end
	end

	local prepared, treeVersion = { }, nil
	for index, entry in ipairs(builds) do
		local ok, result, components, evidence = pcall(function()
			local evaluation = evaluate({ base_xml = entry.base_xml, spec = entry.spec, criteria = arguments.criteria })
			return evaluation, mechanics.referenceComponents(build),
				arguments.audit_feasibility and feasibilityEvidence(criteria, evaluation)
		end)
		if ok then
			check(not treeVersion or treeVersion == result.tree_version, "Use the same passive tree version for all builds.")
			treeVersion = result.tree_version
			prepared[index] = { xml = result.xml, original_skill = result.main_skill,
				original_selection = result.skill_selection, components = components, evidence = evidence }
		else
			prepared[index] = { error = tostring(result) }
		end
	end

	local referenceChanges = { }
	if prepared[1].components then
		for index = 2, #prepared do
			if prepared[index].components then
				t_insert(referenceChanges, { name = builds[index].name, status = "review_candidates",
					changes = mechanics.referenceChanges(prepared[1].components, prepared[index].components) })
			end
		end
	end

	local results, leaders, sensitive = { }, { }, false
	for index, scenario in ipairs(scenarios) do
		local rows = { }
		for buildIndex, entry in ipairs(builds) do
			local preparedBuild = prepared[buildIndex]
			local override = scenario.overrides and scenario.overrides[entry.name]
			local config = copyTable(scenario.config, true)
			for key, value in pairs(override and override.config or { }) do
				config[key] = value
			end
			local row = { name = entry.name, applied_config = config, note = override and override.note,
				original_main_skill = preparedBuild.original_skill, original_selection = preparedBuild.original_selection }
			if preparedBuild.error then
				row.error = preparedBuild.error
			else
				local ok, result, effective, crystal, resolution = pcall(function()
					loadBuild(preparedBuild.xml)
					if arguments.audit_feasibility then
						row.feasibility_evidence = { saved = preparedBuild.evidence, reloaded = feasibilityEvidence(criteria) }
					end
					resetCombatConfig()
					applySpec({ config = config })
					if row.feasibility_evidence then
						row.feasibility_evidence.scenario = feasibilityEvidence(criteria)
					end
					local resolved = selection and selectSkill(selection, arguments.resolve_selection)
					local destroyed = scenario.destroyed_crystal_skill_id
						and evaluateDestroyedCrystal(scenario.destroyed_crystal_skill_id)
					local evaluated = snapshot({ }, criteria, objective)
					if row.feasibility_evidence then
						row.feasibility_evidence.evaluated = feasibilityEvidence(criteria, evaluated)
					end
					return evaluated, effectiveCombatConfig(config), destroyed, resolved
				end)
				if ok then
					row.result = result
					row.effective_combat_config = effective
					row.destroyed_ice_crystal = crystal
					row.selection_resolution = resolution
				else
					row.error = tostring(result)
				end
			end
			rows[buildIndex] = row
		end
		results[index] = { name = scenario.name, config = scenario.config, builds = rows }
		if objective then
			local ranking = optimization.rank(rows, objective, scenario.runtime_checks)
			results[index].ranking = ranking
			if ranking.ranked[1] then
				t_insert(leaders, { scenario = scenario.name, name = ranking.ranked[1].name })
				sensitive = sensitive or ranking.ranked[1].name ~= leaders[1].name
			end
		end
	end
	return { tree_version = treeVersion, calculation = "configured_snapshot", scenarios = results,
		reference_build = builds[1].name, reference_changes = referenceChanges,
		optimization = objective and { anchors = objective.anchors, metric = objective.metric,
			scenario_leaders = leaders, leader_changes_by_scenario = sensitive } }
end

local function reviewSkill(arguments)
	checkFields(arguments, { gem_id = true }, "Skill review")
	local gem = type(arguments.gem_id) == "string" and data.gems[arguments.gem_id]
	local effect = gem and gem.grantedEffect
	check(effect and not effect.support and not effect.hideFromSideBar, "Supply an active gem ID from search_build_data.")
	local types, weapons = { }, { }
	for name, id in pairs(SkillType) do
		if effect.skillTypes and effect.skillTypes[id] then
			t_insert(types, name)
		end
	end
	for name in pairs(effect.weaponTypes or { }) do
		t_insert(weapons, name)
	end
	table.sort(types)
	table.sort(weapons)
	local profile = mechanics.get(latestTreeVersion, effect.id)
	return {
		gem_id = arguments.gem_id, skill = effect.name, skill_id = effect.id,
		description = effect.description, components = skillComponents(effect),
		tree_version = latestTreeVersion, skill_types = types, weapon_types = weapons,
		quality_stats = effect.qualityStats, additional_quality_stats = effect.altQualityStats,
		review_status = profile and "reviewed_profile_available" or "manual_review_required",
		profile = profile,
		anchor_interactions = mechanics.anchorInteractions(latestTreeVersion, "skill", effect.id),
	}
end

local function search(arguments)
	checkFields(arguments, { kind = true, query = true, limit = true }, "Search")
	local kind, query, limit = arguments.kind, arguments.query, arguments.limit or 20
	check(type(query) == "string" and query:match("%S"), "Supply a non-empty search query.")
	check(integer(limit, 1, 50), "Search limit must be between 1 and 50.")
	query = query:lower()
	loadBuild()
	local results = { }
	local function add(entry)
		if entry.name:lower():find(query, 1, true) or tostring(entry.id):lower():find(query, 1, true) then
			t_insert(results, entry)
		end
	end
	if kind == "gems" then
		for id, gem in pairs(build.data.gems) do
			if gem.grantedEffect and not gem.grantedEffect.hideFromSideBar then
				add({ id = id, name = gem.name, support = not not gem.grantedEffect.support, max_level = gem.naturalMaxLevel })
			end
		end
	elseif kind == "classes" then
		for _, class in pairs(build.spec.tree.classes) do
			local ascendancies = { }
			for _, ascendancy in ipairs(class.classes) do
				t_insert(ascendancies, { name = ascendancy.name, start_node = ascendancy.startNodeId })
			end
			add({ id = class.name, name = class.name, start_node = class.startNodeId, ascendancies = ascendancies })
		end
	elseif kind == "passives" then
		for id, node in pairs(build.spec.tree.nodes) do
			add({ id = id, name = node.name, type = node.type, ascendancy = node.ascendancyName, links = node.linkedId })
		end
	elseif kind == "bases" then
		for id, base in pairs(build.data.itemBases) do
			add({ id = id, name = id, type = base.type })
		end
	elseif kind == "uniques" then
		for _, entries in pairs(build.data.uniques) do
			for _, raw in ipairs(entries) do
				local name, base = raw:match("^%s*([^\r\n]+)[\r\n]+([^\r\n]+)")
				if name then
					add({ id = name, name = name, base = base, text = "Rarity: UNIQUE\n" .. raw:gsub("^%s+", "") })
				end
			end
		end
	elseif kind == "config" then
		for id, option in pairs(options) do
			if option.type == "check" or option.type == "list" or option.type == "count" or option.type == "countAllowZero" then
				add({ id = id, name = option.label or id, type = option.type, choices = option.list })
			end
		end
	else
		error("Search kind must be gems, classes, passives, bases, uniques or config.", 0)
	end
	table.sort(results, function(first, second)
		local firstExact, secondExact = first.name:lower() == query, second.name:lower() == query
		if firstExact ~= secondExact then
			return firstExact
		end
		if first.name ~= second.name then
			return first.name < second.name
		end
		return tostring(first.id) < tostring(second.id)
	end)
	for index = #results, limit + 1, -1 do
		results[index] = nil
	end
	return { tree_version = build.spec.treeVersion, results = results }
end

local function reviewAnchor(arguments)
	checkFields(arguments, { kind = true, id = true, item_text = true }, "Anchor review")
	local item, id, variantStatus
	if arguments.kind == "item" then
		check((arguments.id == nil) ~= (arguments.item_text == nil), "Supply exactly one item ID or item_text.")
		if arguments.item_text ~= nil then
			check(type(arguments.item_text) == "string" and arguments.item_text:match("%S"), "Supply PoB item text.")
			loadBuild()
			item = new("Item"):Item(arguments.item_text)
			check(item.base, "Unrecognized item base.")
			id = item.title or item.name
			variantStatus = item.variantList and #item.variantList > 1
				and not arguments.item_text:find("Selected Variant:", 1, true) and "unspecified" or "resolved"
		else
			local matches = { }
			for _, entry in ipairs(search({ kind = "uniques", query = arguments.id, limit = 50 }).results) do
				if entry.id:lower() == arguments.id:lower() then
					t_insert(matches, entry)
				end
			end
			check(#matches > 0, "Unknown unique item ID: " .. arguments.id)
			id = matches[1].id
			if #matches == 1 then
				item = new("Item"):Item(matches[1].text)
				variantStatus = item.variantList and #item.variantList > 1 and "unspecified" or "resolved"
			else
				variantStatus = "unspecified"
			end
		end
	elseif arguments.kind == "passive" then
		check(arguments.item_text == nil and integer(arguments.id, 1, 65535), "Supply a passive node ID.")
		loadBuild()
		id = arguments.id
		check(build.spec.tree.nodes[id], "Unknown passive node ID: " .. id)
	else
		error("Anchor review kind must be item or passive.", 0)
	end

	local interactions = mechanics.anchorInteractions(build.spec.treeVersion, arguments.kind, id)
	local status = #interactions > 0 and variantStatus ~= "unspecified" and "reviewed_profile_available" or "manual_review_required"
	local result = { kind = arguments.kind, id = id, tree_version = build.spec.treeVersion,
		review_status = status, variant_status = variantStatus, interactions = interactions }
	if arguments.kind == "passive" then
		local node = build.spec.tree.nodes[id]
		result.name, result.stat_descriptions = node.dn, node.sd
	elseif item then
		result.name, result.base = item.name, item.baseName
		result.modifiers = { }
		result.granted_skills = { }
		for _, line in ipairs(item.explicitModLines or { }) do
			t_insert(result.modifiers, line.line)
		end
		for _, grant in ipairs(item.grantedSkills or { }) do
			local skill = data.skills[grant.skillId]
			t_insert(result.granted_skills, { skill_id = grant.skillId, level = grant.level, name = skill and skill.name })
		end
		for _, interaction in ipairs(interactions) do
			if interaction.item_flag and not optimization.hasItemFlag(item, interaction.item_flag) then
				result.review_status = "manual_review_required"
			end
		end
	end
	return result
end

local function generationData(arguments)
	checkFields(arguments, { skill = true, item = true }, "Generation data")
	loadBuild()
	local item, itemReview
	if arguments.item then
		check(type(arguments.item) == "string", "Required item must be a unique item name.")
		for _, entry in ipairs(search({ kind = "uniques", query = arguments.item, limit = 50 }).results) do
			if entry.name:lower() == arguments.item:lower() then
				check(not item, "Required item is ambiguous. Supply an explicit equipment catalog in a future version.")
				item = entry
			end
		end
		check(item, "Unknown required unique item.")
		itemReview = reviewAnchor({ kind = "item", item_text = item.text })
		item.type = new("Item"):Item(item.text).base.type
	end
	local requested, matches = arguments.skill, { }
	if not requested and itemReview then
		for _, interaction in ipairs(itemReview.interactions) do
			for _, id in ipairs(interaction.skills or { }) do
				matches[id] = true
			end
		end
		for _, grant in ipairs(itemReview.granted_skills) do
			matches[grant.skill_id] = true
		end
	end
	local skills, namedGems = { }, { }
	for id, gem in pairs(data.gems) do
		local effect = gem.grantedEffect
		if effect and not effect.support and not effect.hideFromSideBar and (
			requested and (id == requested or effect.id == requested or gem.name:lower() == requested:lower())
			or not requested and matches[effect.id]
		) then
			local review = reviewSkill({ gem_id = id })
			review.tags = gem.tags
			review.color = effect.color
			t_insert(skills, review)
			if requested and gem.name:lower() == requested:lower() and (gem.Tier or 0) > 0 then
				t_insert(namedGems, review)
			end
		end
	end
	if #skills > 1 and #namedGems == 1 then
		skills = namedGems
	end
	table.sort(skills, function(a, b) return a.gem_id < b.gem_id end)
	check(#skills > 0, "No generatable active gem resolved. Supply a main skill for this item.")
	local bases = { }
	for name, variants in pairs(data.itemBasesByName) do
		local base = variants[1]
		local req = base.req or { }
		t_insert(bases, { name = name, type = base.type, tags = base.tags,
			req = { level = req.level or 0, str = req.str or 0, dex = req.dex or 0, int = req.int or 0 },
			weapon = base.weapon, armour = base.armour })
	end
	table.sort(bases, function(a, b) return a.name < b.name end)
	local classes = { }
	for _, class in pairs(build.spec.tree.classes) do
		local ascendancies = { }
		for _, ascendancy in ipairs(class.classes) do
			t_insert(ascendancies, { name = ascendancy.name, start_node = ascendancy.startNodeId })
		end
		t_insert(classes, { name = class.name, start_node = class.startNodeId, ascendancies = ascendancies })
	end
	table.sort(classes, function(a, b) return a.name < b.name end)
	local nodes = { }
	for id, node in pairs(build.spec.tree.nodes) do
		nodes[tostring(id)] = {
			connections = node.connections, stats = node.stats,
			ascendancyName = node.ascendancyName, classesStart = node.classesStart,
			isAscendancyStart = node.isAscendancyStart, isProxy = node.isProxy,
			isOnlyImage = node.isOnlyImage, isJewelSocket = node.isJewelSocket,
			isMastery = node.isMastery, isMultipleChoice = node.isMultipleChoice,
			isMultipleChoiceOption = node.isMultipleChoiceOption, isKeystone = node.isKeystone,
		}
	end
	return { tree_version = build.spec.treeVersion, skills = skills, bases = bases,
		classes = classes, nodes = nodes,
		item = item, item_review = itemReview }
end

return {
	run = function(action, arguments)
		local operation = ({ evaluate = evaluate, compare = compare, search = search,
			review_skill = reviewSkill, review_anchor = reviewAnchor, generation_data = generationData, compare_scenarios = compareScenarios,
			screen_scenarios = function(input) return compareScenarios(input, true) end })[action]
		check(operation, "Unknown Build Maker operation.")
		return operation(arguments)
	end,
}
