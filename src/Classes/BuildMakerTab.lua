-- Local request generation, matched comparisons and saving generated builds.
local jobs = LoadModule("Modules/BuildMakerJobs")
local Tab = newClass("BuildMakerTab", "ControlHost", "Control")

local function sorted(list)
	table.sort(list, function(a, b) return a.label < b.label end)
	return list
end

local function number(value)
	return type(value) == "number" and string.format("%.1f", value) or "--"
end

function Tab:BuildMakerTab(build)
	self:ControlHost()
	self:Control()
	self.build = build
	self.status = "Choose a main skill, a unique item, or both."
	self.advanced = false
	self.scroll = 0
	local anchor = { "TOPLEFT", self, "TOPLEFT" }
	local function changed() self.result = nil; self.status = "Ready to generate with these settings." end
	local width = 420
	local skills, items, ascendancies = {}, {}, {}
	for id, gem in pairs(build.data.gems) do
		local effect = gem.grantedEffect
		if effect and not effect.support and not effect.hideFromSideBar and effect.skillTypes
			and (effect.skillTypes[SkillType.Attack] or effect.skillTypes[SkillType.Spell])
			and not effect.skillTypes[SkillType.Minion] and not effect.skillTypes[SkillType.Meta] then
			table.insert(skills, { label = gem.name, id = id })
		end
	end
	for _, list in pairs(build.data.uniques) do
		for _, raw in ipairs(list) do
			local name = raw:match("^%s*([^\r\n]+)")
			if name then items[name] = true end
		end
	end
	local itemList = {}
	for name in pairs(items) do table.insert(itemList, { label = name, id = name }) end
	for _, class in pairs(build.spec.tree.classes) do
		for _, ascendancy in ipairs(class.classes) do
			table.insert(ascendancies, { label = ascendancy.name, id = ascendancy.name })
		end
	end
	sorted(skills); sorted(itemList); sorted(ascendancies)
	table.insert(skills, 1, { label = "Find a skill from the required item" })
	table.insert(itemList, 1, { label = "None" })
	table.insert(ascendancies, 1, { label = "Choose automatically" })
	self.controls.skillLabel = new("LabelControl"):LabelControl(anchor, { 24, 100, 0, 16 }, "Main skill")
	self.controls.skill = new("DropDownControl"):DropDownControl(anchor, { 170, 94, width, 24 }, skills, changed)
	self.controls.itemLabel = new("LabelControl"):LabelControl(anchor, { 24, 140, 0, 16 }, "Required unique")
	self.controls.item = new("DropDownControl"):DropDownControl(anchor, { 170, 134, width, 24 }, itemList, changed)
	self.controls.ascendLabel = new("LabelControl"):LabelControl(anchor, { 24, 180, 0, 16 }, "Ascendancy")
	self.controls.ascendancy = new("DropDownControl"):DropDownControl(anchor, { 170, 174, width, 24 }, ascendancies, changed)
	self.controls.advanced = new("ButtonControl"):ButtonControl(anchor, { 24, 218, 150, 22 }, function()
		return self.advanced and "Hide options" or "More options"
	end, function() self.advanced = not self.advanced end)
	self.controls.levelLabel = new("LabelControl"):LabelControl(anchor, { 24, 260, 0, 16 }, "Level")
	self.controls.level = new("EditControl"):EditControl(anchor, { 76, 254, 88, 24 }, "90", nil, "%D", 3, changed)
	self.controls.mana = new("DropDownControl"):DropDownControl(anchor, { 170, 254, width, 24 }, {
		{ label = "Require repeated-cast mana sustain", id = "repeated_cast" },
		{ label = "Check one use; report repeated-cast balance", id = "single_cast" },
	}, changed)
	self.controls.effortLabel = new("LabelControl"):LabelControl(anchor, { 24, 296, 0, 16 }, "Search")
	self.controls.effort = new("DropDownControl"):DropDownControl(anchor, { 170, 290, width, 24 }, {
		{ label = "Standard", id = 24 }, { label = "Quick", id = 16 }, { label = "Extended limit", id = 48 },
	}, changed)
	self.controls.frenzy = new("CheckBoxControl"):CheckBoxControl(anchor, { 24, 330, 18 }, "Also check one assumed Frenzy charge", changed, nil, false)
	self.controls.frenzy.labelRight = true
	for _, key in ipairs({ "levelLabel", "level", "mana", "effortLabel", "effort", "frenzy" }) do
		self.controls[key].shown = function() return self.advanced end
	end
	self.controls.generate = new("ButtonControl"):ButtonControl(anchor, { 24, function() return self:ActionY() end, 160, 28 },
		"Generate build", function() self:Generate() end)
	self.controls.cancel = new("ButtonControl"):ButtonControl(anchor, { 196, function() return self:ActionY() end, 90, 28 },
		"Cancel", function() jobs.cancel(self.job); self.status = "Cancelling..." end)
	self.controls.cancel.shown = function() return self.job ~= nil end
	self.controls.scene = new("DropDownControl"):DropDownControl(anchor, { 24, function() return self:ResultY() + 34 end, width, 24 }, {})
	self.controls.scene.shown = function() return self.result and self.result.share_code ~= nil end
	self.controls.inspect = new("ButtonControl"):ButtonControl(anchor, { 24, function() return self:ResultY() + 278 end, 150, 26 },
		"Inspect changes", function()
			if self.build.compareTab:ImportBuild(self.result.xml, "Build Maker draft") then
				self.build.viewMode = "COMPARE"
			end
		end)
	self.controls.save = new("ButtonControl"):ButtonControl(anchor, { 186, function() return self:ResultY() + 278 end, 170, 26 },
		"Save as new build", function() self:SaveResult() end)
	self.controls.copy = new("ButtonControl"):ButtonControl(anchor, { 24, function() return self:ResultY() + 316 end, 150, 24 },
		"Copy PoB code", function() Copy(self.result.share_code); self.status = "PoB code copied." end)
	self.controls.details = new("ButtonControl"):ButtonControl(anchor, { 186, function() return self:ResultY() + 316 end, 170, 24 },
		"Checks and assumptions", function() self.showDetails = not self.showDetails end)
	for _, key in ipairs({ "inspect", "save", "copy", "details" }) do
		self.controls[key].shown = function() return self.result and self.result.share_code ~= nil end
	end
	for _, key in ipairs({ "skill", "item", "ascendancy", "level", "mana", "effort", "frenzy", "generate" }) do
		self.controls[key].enabled = function() return self.job == nil end
	end
	for _, key in ipairs({ "skill", "item", "ascendancy", "mana", "effort" }) do
		self.controls[key].width = function() return math.min(420, self.width - 194) end
	end
	self.controls.scene.width = function() return math.min(420, self.width - 60) end
	self.controls.scrollBar = new("ScrollBarControl"):ScrollBarControl(nil, { 0, 0, 18, 100 }, 40, nil, true)
	return self
end

function Tab:ActionY() return self.advanced and 370 or 264 end
function Tab:ResultY() return self:ActionY() + 92 end

function Tab:Generate()
	local skill, item = self.controls.skill:GetSelValue().id, self.controls.item:GetSelValue().id
	if not skill and not item then
		self.status = "Choose a main skill or a required unique item first."
		return
	end
	local level = tonumber(self.controls.level.buf)
	if not level or level < 70 or level > 100 then
		self.status = "Choose a character level from 70 to 100."
		return
	end
	local arguments = { skill = skill, item = item, ascendancy = self.controls.ascendancy:GetSelValue().id,
		level = level, max_evaluations = self.controls.effort:GetSelValue().id,
		criteria = { mana_mode = self.controls.mana:GetSelValue().id } }
	if self.controls.frenzy.state then
		arguments.scenarios = {
			{ name = "Pinnacle opening", config = { enemyIsBoss = "Pinnacle", enemyLevel = 82, enemyDistance = 30,
				useFrenzyCharges = false, usePowerCharges = false, useEnduranceCharges = false } },
			{ name = "One assumed Frenzy charge", config = { enemyIsBoss = "Pinnacle", enemyLevel = 82, enemyDistance = 30,
				useFrenzyCharges = true, overrideFrenzyCharges = 1, usePowerCharges = false, useEnduranceCharges = false },
				runtime_checks = { "Verify Frenzy generation and consumption in play." } },
		}
	end
	local job, err = jobs.start(arguments, self.build:SaveDB("Build Maker comparison"))
	if not job then self.status = err; return end
	self.result = nil
	self.job = job
	self.status = "Starting Build Maker..."
	self.lastPoll = 0
end

function Tab:Poll()
	if not self.job or GetTime() - (self.lastPoll or 0) < 300 then return end
	self.lastPoll = GetTime()
	local reply, progress = jobs.poll(self.job)
	if reply then
		self.job = nil
		if not reply.ok then
			self.status = reply.cancelled and "Cancelled. You can change the settings and try again." or reply.error
			return
		end
		self.result = reply.result
		self.status = self.result.share_code and "Draft ready. Review the comparison, then save a new build." or "No build passed these settings."
		local list = {}
		for _, scene in ipairs(self.result.scope.scenarios) do table.insert(list, { label = scene.name }) end
		self.controls.scene:ResetSearch()
		self.controls.scene:SetList(list)
		self.controls.scene:SetSel(1)
	elseif progress then
		self.status = progress.stage .. " · " .. (progress.completed or 0) .. " evaluations completed"
	end
end

function Tab:Stop()
	jobs.cancel(self.job)
	jobs.close(self.job)
	self.job = nil
end

function Tab:SaveResult()
	local xml = self.result.xml
	local controls = {}
	local selected = self.result.evaluation.scenarios[1].builds[1].result
	local default = (selected and selected.main_skill or "Generated build") .. " - Build Maker"
	controls.label = new("LabelControl"):LabelControl(nil, { 0, 18, 0, 16 }, "Name your new build")
	controls.edit = new("EditControl"):EditControl(nil, { 0, 42, 440, 24 }, default:gsub('[\\/:%*%?"<>|%c]', "-"), nil, '\\/:%*%?"<>|%c', 100)
	controls.folder = new("FolderListControl"):FolderListControl(nil, { 0, 95, 440, 110 }, self.build.dbFileSubPath or "")
	controls.message = new("LabelControl"):LabelControl(nil, { 0, 220, 0, 14 }, "")
	controls.save = new("ButtonControl"):ButtonControl(nil, { -50, 250, 90, 24 }, "Save", function()
		local name = controls.edit.buf:match("^%s*(.-)%s*$")
		if not name or name == "" or name:match("[%. ]$") then controls.message.label = "Enter a valid build name."; return end
		local path = main.buildPath .. controls.folder.subPath .. name .. ".xml"
		local ok, err = jobs.saveNew(path, xml)
		if not ok then controls.message.label = err; return end
		main.modes.LIST.indexedBuildPath = nil
		main:ClosePopup()
		self.status = "Saved " .. name .. ". Open it from your build list."
	end)
	controls.close = new("ButtonControl"):ButtonControl(nil, { 55, 250, 90, 24 }, "Cancel", function() main:ClosePopup() end)
	main:OpenPopup(460, 285, "Save generated build", controls, "save", "edit", "close")
end

function Tab:DrawText(text, y, size, color)
	local line, cursor = "", y
	for word in tostring(text):gmatch("%S+") do
		local nextLine = line == "" and word or line .. " " .. word
		if DrawStringWidth(size, "VAR", nextLine) > self.width - 60 and line ~= "" then
			DrawString(self.x + 24, self.y + cursor, "LEFT", size, "VAR", (color or "^7") .. line)
			cursor, line = cursor + size + 5, word
		else line = nextLine end
	end
	if line ~= "" then DrawString(self.x + 24, self.y + cursor, "LEFT", size, "VAR", (color or "^7") .. line) end
	return cursor + size + 5
end

function Tab:DrawResult()
	local result = self.result
	if not result then return end
	local y = self:ResultY()
	self:DrawText(result.share_code and "Review your draft" or "What needs attention", y, 20)
	if not result.share_code then
		local cursor = y + 34
		local shown = {}
		local names = { Fire_resistance = "Fire resistance", Cold_resistance = "Cold resistance",
			Lightning_resistance = "Lightning resistance", Chaos_resistance = "Chaos resistance",
			mana_pool = "Available mana", mana_sustain = "Mana sustain", spirit = "Available Spirit",
			pob_warnings = "PoB requirements", ward_pool = "Available Ward" }
		for _, row in ipairs(result.candidates or {}) do
			local issues = {}
			if row.error then table.insert(issues, row.error) end
			for key, check in pairs(row.feasibility and row.feasibility.checks or {}) do
				if check.status == "unmet" or check.status == "unknown" then
					table.insert(issues, (names[key] or key) .. (check.actual and " " .. number(check.actual) or ""))
				end
			end
			for _, warning in ipairs(row.warnings or {}) do table.insert(issues, warning) end
			for _, issue in ipairs(issues) do
				if not shown[issue] then
					cursor = self:DrawText(issue, cursor, 14, "^xFFCC66")
					shown[issue] = true
				end
			end
		end
		self.contentHeight = cursor + 32
		return
	end
	local index = self.controls.scene.selIndex or 1
	local scene = result.current_comparison and result.current_comparison.scenarios[index]
	local current, generated
	if scene then
		current = scene.builds[1].result
		generated = scene.builds[2].result
	end
	generated = generated or result.evaluation.scenarios[index].builds[1].result
	local col1, col2 = math.min(230, self.width * .48), math.min(390, self.width * .76)
	DrawString(self.x + col1, self.y + y + 76, "LEFT", 14, "VAR", "^7Current snapshot")
	DrawString(self.x + col2, self.y + y + 76, "LEFT", 14, "VAR", "^7Generated")
	local rows = {
		{ result.metric == "AverageDamage" and "Damage / hit" or "Damage / second", result.metric },
		{ "Life", "Life" }, { "Physical max hit", "PhysicalMaximumHitTaken" },
	}
	for position, row in ipairs(rows) do
		local rowY = self.y + y + 100 + (position - 1) * 24
		DrawString(self.x + 24, rowY, "LEFT", 14, "VAR", "^7" .. row[1])
		DrawString(self.x + col1, rowY, "LEFT", 14, "VAR", "^7" .. number(current and current.stats[row[2]]))
		DrawString(self.x + col2, rowY, "LEFT", 14, "VAR", "^7" .. number(generated and generated.stats[row[2]]))
	end
	DrawString(self.x + 24, self.y + y + 172, "LEFT", 14, "VAR", "^7Mana margin / sec")
	DrawString(self.x + col1, self.y + y + 172, "LEFT", 14, "VAR", "^7" .. number(current and current.feasibility.repeated_cast_mana_balance))
	DrawString(self.x + col2, self.y + y + 172, "LEFT", 14, "VAR", "^7" .. number(generated and generated.feasibility.repeated_cast_mana_balance))
	local review = not current or current.feasibility.status ~= "met"
		or not generated or generated.feasibility.status ~= "met"
		or table.concat(current.skill_selection.execution_modes, ",") ~= table.concat(generated.skill_selection.execution_modes, ",")
	self:DrawText(review and "Comparison needs review. Check skill availability, requirements and execution mode."
		or "Matched boss conditions. Both snapshots pass the selected PoB checks.", y + 204, 14, review and "^xFFCC66" or "^x88DD88")
	self:DrawText("Modeled equipment. Crafting, prices and actual combat uptime still need verification.", y + 242, 14, "^xFFCC66")
	self:DrawText("Level " .. result.spec.level .. " " .. result.spec.class .. " / " .. result.spec.ascendancy
		.. " · main gem level " .. result.spec.skills[1][1].level, y + 354, 13, "^8")
	self:DrawText("Inspect changes uses each build's saved settings.", y + 382, 13, "^8")
	self.contentHeight = y + 436
	if self.showDetails then
		local cursor = y + 420
		for _, assumption in ipairs(result.assumptions or {}) do cursor = self:DrawText(assumption, cursor, 14) end
		local config = result.scope.scenarios[index].config
		cursor = self:DrawText("Boss level " .. tostring(config.enemyLevel) .. ", distance " .. tostring(config.enemyDistance or "default")
			.. ". Mana check: " .. result.scope.criteria.mana_mode, cursor, 14)
		if result.comparison_error then
			cursor = self:DrawText(result.comparison_error, cursor, 14, "^xFFCC66")
		end
		for _, row in ipairs(scene and scene.builds or result.evaluation.scenarios[index].builds) do
			if row.error then cursor = self:DrawText(row.name .. " — " .. row.error, cursor, 14, "^xFFCC66") end
			for key, check in pairs(row.result and row.result.feasibility.checks or {}) do
				if check.status ~= "met" then
					cursor = self:DrawText(row.name .. " — " .. key .. ": " .. check.status, cursor, 14, "^xFFCC66")
				end
			end
			for _, warning in ipairs(row.result and row.result.warnings or {}) do
				cursor = self:DrawText(row.name .. " — " .. warning, cursor, 14, "^xFFCC66")
			end
		end
		self.contentHeight = cursor + 32
	end
end

function Tab:Draw(viewPort, inputEvents)
	self.width, self.height = viewPort.width, viewPort.height
	local bar = self.controls.scrollBar
	bar.x, bar.y, bar.height = viewPort.x + viewPort.width - 20, viewPort.y, viewPort.height
	bar:SetContentDimension(self.contentHeight or 560, viewPort.height)
	for index, event in pairs(inputEvents) do
		if isMouseInRegion(viewPort) and not self.selControl and event.type == "KeyDown" then
			if event.key == "WHEELDOWN" then bar:Scroll(1); inputEvents[index] = nil end
			if event.key == "WHEELUP" then bar:Scroll(-1); inputEvents[index] = nil end
		end
	end
	self.x, self.y = viewPort.x, viewPort.y - bar.offset
	self.contentHeight = self:ResultY() + 80
	self:ProcessControlsInput(inputEvents, viewPort)
	main:DrawBackground(viewPort)
	self:DrawText("Build Maker", 18, 24)
	self:DrawText("Choose a skill or unique item. Generate, review and save your draft.", 54, 16)
	self:DrawText(self.status, self:ActionY() + 40, 14)
	self:DrawResult()
	self:DrawControls(viewPort)
end
