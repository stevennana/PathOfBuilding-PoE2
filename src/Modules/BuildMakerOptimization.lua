local optimization = { }
local metrics = {
	AverageDamage = "damage per hit",
	CombinedDPS = "damage per second",
	TotalDPS = "damage per second",
	PhysicalMaximumHitTaken = "damage",
	EnergyShield = "energy shield",
	NetManaRegen = "mana per second",
}

function optimization.validate(input, checkFields, check, isArray)
	checkFields(input, { anchors = true, metric = true }, "Optimization")
	check(type(input.metric) == "string" and metrics[input.metric], "Unsupported optimization metric.")
	check(isArray(input.anchors) and #input.anchors >= 1 and #input.anchors <= 6,
		"Optimization requires one to six anchors.")
	for _, anchor in ipairs(input.anchors) do
		checkFields(anchor, { kind = true, id = true, slot = true, modifier = true }, "Build anchor")
		if anchor.kind == "passive" then
			check(type(anchor.id) == "number" and anchor.id > 0 and anchor.id % 1 == 0,
				"Passive anchor requires a positive integer node ID.")
		else
			check(anchor.kind == "item" or anchor.kind == "skill", "Anchor kind must be item, skill or passive.")
			check(type(anchor.id) == "string" and anchor.id:match("%S"), "Anchor requires a non-empty ID.")
		end
		check(anchor.slot == nil or (anchor.kind == "item" and type(anchor.slot) == "string" and anchor.slot:match("%S")),
			"An anchor slot requires an item anchor and a valid slot name.")
		check(anchor.modifier == nil or (anchor.kind == "item" and type(anchor.modifier) == "string" and anchor.modifier:match("%S")),
			"An anchor modifier requires an item anchor and a parsed modifier name.")
	end
end

function optimization.hasItemFlag(item, name)
	for _, mod in ipairs(item.baseModList or { }) do
		if mod.name == name and mod.type == "FLAG" and mod.value == true then
			return true
		end
	end
	return false
end

function optimization.skillSources(build)
	local player = build.calcsTab.mainEnv.player
	local sources = { }
	for _, skill in ipairs(player.activeSkillList) do
		local effect, group = skill.activeEffect, skill.socketGroup
		local granted = effect.grantedEffect
		if not effect.statSet.skillFlags.disable and (not group or group.enabled ~= false) then
			local source = { status = "available" }
			if granted.fromTree then
				local node = group and group.sourceNode
				source.status = node and build.spec.allocNodes[node.id] and "available" or "unresolved_grant"
				source.passive_id = node and node.id
			elseif granted.fromItem then
				local item = group and group.sourceItem
				local slot = group and group.slot
				local activeSlot = slot and slot:gsub(" Swap$", "")
				source.status = item and player.itemList[activeSlot] == item and "available"
					or group and group.source == "Default Attack" and "available" or "unresolved_grant"
				source.item = item and item.name
				source.slot = slot
			end
			if skill.skillTypes[SkillType.SupportedByHollowForm] then
				local node = group and group.sourceNode
				source.status = node and build.spec.allocNodes[node.id] and "available" or "unresolved_grant"
				source.passive_id = node and node.id
				source.linked_through = "MetaHollowFormPlayer"
			end
			if source.status == "available" and granted.id == "MetaHollowFormPlayer" then
				source.status = "missing_linked_attack"
				for index = 2, #group.gemList do
					local gem = group.gemList[index]
					local candidate = gem.grantedEffect or gem.gemData and gem.gemData.grantedEffect
					if gem.enabled ~= false and candidate and not candidate.support then
						source.status = "ineligible_linked_attack"
					end
				end
				for _, linked in ipairs(player.activeSkillList) do
					if linked.socketGroup == group and linked.skillTypes[SkillType.SupportedByHollowForm]
						and not linked.activeEffect.statSet.skillFlags.disable then
						source.status = "available"
						source.linked_attack = linked.activeEffect.grantedEffect.id
						break
					end
				end
			end
			-- An unresolved duplicate must never mask a valid grant.
			if not sources[granted.id] or source.status == "available" then
				sources[granted.id] = source
			end
		end
	end
	return sources
end

function optimization.checkAnchors(build, input, skillSources)
	local checks = { }
	local items = build.calcsTab.mainEnv.player.itemList
	for _, anchor in ipairs(input.anchors) do
		local source
		if anchor.kind == "skill" then
			source = skillSources[anchor.id]
		elseif anchor.kind == "passive" then
			local node = build.spec.allocNodes[anchor.id]
			if node then
				source = { status = "available", passive_id = node.id, name = node.dn }
			end
		else
			for slot, item in pairsSortByKey(items) do
				if (not anchor.slot or anchor.slot == slot) and (item.title == anchor.id or item.name == anchor.id)
					and (not anchor.modifier or optimization.hasItemFlag(item, anchor.modifier)) then
					source = { status = "available", slot = slot, item = item.name, modifier = anchor.modifier }
					break
				end
			end
		end
		table.insert(checks, { anchor = anchor, source = source or { status = "missing" } })
	end
	return checks
end

function optimization.rank(rows, input, runtimeChecks)
	local ranked, excluded = { }, { }
	for _, row in ipairs(rows) do
		local result = row.result
		local reason = row.error and "evaluation_error"
		if result then
			for _, check in ipairs(result.anchor_checks) do
				if check.source.status ~= "available" then
					reason = "anchor_unavailable"
					break
				end
			end
			local selected = result.skill_selection and result.skill_sources[result.skill_selection.skill_id]
			if not reason and (not selected or selected.status ~= "available") then
				reason = "selection_unavailable"
			end
			if not reason and result.feasibility.status ~= "met" then
				reason = "feasibility_" .. result.feasibility.status
			end
			if not reason and result.stats[input.metric] == nil then
				reason = "missing_metric"
			end
		end
		if reason then
			table.insert(excluded, { name = row.name, reason = reason })
		else
			table.insert(ranked, { name = row.name, value = result.stats[input.metric] })
		end
	end
	table.sort(ranked, function(a, b)
		return a.value > b.value or (a.value == b.value and a.name < b.name)
	end)
	local pending = runtimeChecks and #runtimeChecks > 0
	return {
		metric = input.metric, unit = metrics[input.metric],
		status = #ranked == 0 and "no_eligible_candidates" or pending and "conditional" or "configured",
		ranked = ranked, excluded = excluded, runtime_checks = runtimeChecks,
	}
end

return optimization
