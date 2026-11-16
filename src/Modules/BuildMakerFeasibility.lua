local feasibility = { }
local damageTypes = { "Fire", "Cold", "Lightning", "Chaos" }
local resistanceFields = { Fire = true, Cold = true, Lightning = true, Chaos = true }

function feasibility.criteria(input, checkFields, check)
	if input == nil then
		input = { }
	end
	checkFields(input, { mana_mode = true, minimum_resistances = true }, "Feasibility criteria")
	check(input.mana_mode == nil or input.mana_mode == "single_cast" or input.mana_mode == "repeated_cast",
		"mana_mode must be single_cast or repeated_cast.")
	local thresholds = { Fire = 75, Cold = 75, Lightning = 75, Chaos = 75 }
	if input.minimum_resistances ~= nil then
		checkFields(input.minimum_resistances, resistanceFields, "Minimum resistances")
		for damageType, value in pairs(input.minimum_resistances) do
			check(type(value) == "number" and math.abs(value) < math.huge, "Minimum resistance must be numeric: " .. damageType)
			thresholds[damageType] = value
		end
	end
	return { mana_mode = input.mana_mode or "repeated_cast", minimum_resistances = thresholds }
end

local function minimum(actual, target)
	local status = "unknown"
	if actual ~= nil then
		status = actual >= target and "met" or "unmet"
	end
	return { status = status, actual = actual, minimum = target }
end

local function resourcePool(available, cost)
	if not cost or cost <= 0 then
		return { status = "not_applicable" }
	end
	local result = minimum(available, cost)
	result.available = available
	result.cost = cost
	return result
end

function feasibility.assess(stats, warnings, criteria, critRecently)
	local informational = { }
	for _, warning in ipairs(warnings) do
		-- PoB reports unused points for the smaller set after checking both caps.
		if warning:match("^You have %d+ Weapon set [12] passives available$") then
			table.insert(informational, warning)
		end
	end
	local blockingCount = #warnings - #informational
	local balance
	if stats.ManaRegenRecovery ~= nil and stats.ManaPerSecondCost ~= nil then
		balance = stats.ManaRegenRecovery - stats.ManaPerSecondCost
	end
	local poolMargin
	if stats.ManaUnreserved ~= nil and stats.ManaCost ~= nil then
		poolMargin = stats.ManaUnreserved - stats.ManaCost
	end
	local checks = {
		mana_pool = minimum(poolMargin, 0),
		ward_pool = resourcePool(stats.Ward, stats.WardCost),
		spirit = minimum(stats.SpiritUnreserved, 0),
		pob_warnings = { status = blockingCount == 0 and "met" or "unmet", count = #warnings,
			blocking_count = blockingCount },
	}
	if criteria.mana_mode == "repeated_cast" then
		checks.mana_sustain = minimum(balance, 0)
	else
		checks.mana_sustain = { status = "not_applicable", actual = balance }
	end
	local below = { }
	for _, damageType in ipairs(damageTypes) do
		local actual = stats[damageType .. "Resist"]
		checks[damageType .. "_resistance"] = minimum(actual, criteria.minimum_resistances[damageType])
		if actual ~= nil and actual < 75 then
			table.insert(below, damageType)
		end
	end
	local status = "met"
	for _, result in pairs(checks) do
		if result.status == "unmet" then
			status = "unmet"
			break
		elseif result.status == "unknown" then
			status = "unknown"
		end
	end
	local fits
	if poolMargin ~= nil then
		fits = poolMargin >= 0
	end
	return {
		criteria = criteria,
		checks = checks,
		informational_warnings = informational,
		status = status,
		passes_snapshot_checks = status == "met",
		resistances_below_75 = below,
		repeated_cast_mana_balance = balance,
		cast_fits_mana_pool = fits,
		recent_critical_hit_configured = critRecently == true,
		rotation_verified = false,
	}
end

return feasibility
