-- Publish the last completed UI calculation for readers independent of OnFrame.
local json = require("dkjson")
local ffi = require("ffi")
local directory = ...
local kernel, wide
if ffi.os == "Windows" then
	ffi.cdef[[
		int __stdcall MoveFileExW(const wchar_t*, const wchar_t*, unsigned long);
		int __stdcall MultiByteToWideChar(unsigned int, unsigned long, const char*, int, wchar_t*, int);
		unsigned long __stdcall GetCurrentProcessId(void);
	]]
	kernel = ffi.load("kernel32")
	wide = function(text)
		local size = kernel.MultiByteToWideChar(65001, 0, text, -1, nil, 0)
		local buffer = ffi.new("wchar_t[?]", size)
		kernel.MultiByteToWideChar(65001, 0, text, -1, buffer, size)
		return buffer
	end
end
local pid = kernel and tonumber(kernel.GetCurrentProcessId()) or 0
local session = os.time() .. "-" .. pid .. "-" .. GetTime()
local snapshot = { state = { protocol = 2, session_id = session, pid = pid, phase = "starting" } }
local folder = directory .. "/build-snapshots/"
MakeDir(folder)

function snapshot:Write(path, text)
	local temporary = path .. "." .. session .. ".tmp"
	local file, err = io.open(temporary, "wb")
	if not file then error(err) end
	local ok, writeError = file:write(text)
	local closed, closeError = file:close()
	if not ok or not closed then
		os.remove(temporary)
		error(writeError or closeError)
	end
	if kernel then
		ok = kernel.MoveFileExW(wide(temporary), wide(path), 9) ~= 0 -- replace, write through
	else
		ok, err = os.rename(temporary, path)
	end
	if not ok then os.remove(temporary); error(err or "Could not publish bridge data.") end
end

function snapshot:WriteState()
	self.state.heartbeat_at = os.time()
	self:Write(directory .. "/build-state.json", json.encode(self.state))
	self.lastHeartbeat = GetTime()
end

local function signature(build)
	local result = { build.savers, build.outputRevision, build.buildName, build.dbFileName or false,
		build.notesTab.controls.edit.buf, build.notesTab.showColorCodes }
	for _, saver in pairsSortByKey(build.savers) do
		result[#result + 1] = saver.undo and saver.undo[1] or saver
	end
	-- Party text/options can change without causing another calculation.
	for _, control in pairsSortByKey(build.partyTab.controls) do
		if control.buf ~= nil then result[#result + 1] = control.buf end
		if control.state ~= nil then result[#result + 1] = control.state end
		if control.selIndex ~= nil then result[#result + 1] = control.selIndex end
	end
	result[#result + 1] = build.partyTab.enableExportBuffs
	return result
end

local function same(a, b)
	if not a or not b or #a ~= #b then return false end
	for index, value in ipairs(a) do if value ~= b[index] then return false end end
	return true
end

function snapshot:Publish(build)
	local started = GetTime()
	local xml = assert(build:SaveDB("Codex build snapshot", true), "Could not serialize the active build.")
	local parsed, err = common.xml.ParseXML(xml)
	assert(parsed, err)
	local node
	for _, child in ipairs(parsed[1]) do if child.elem == "Build" then node = child; break end end
	assert(node, "The build snapshot has no Build section.")
	local summary = { name = build.buildName, PlayerStat = {}, MinionStat = {}, FullDPSSkill = {} }
	for key, value in pairs(node.attrib) do summary[key] = value end
	for _, child in ipairs(node) do
		if summary[child.elem] then table.insert(summary[child.elem], child.attrib) end
	end
	self.revision = (self.revision or 0) + 1
	local id = session .. "-" .. self.revision
	self:Write(folder .. id .. ".xml", xml)
	self:Write(folder .. id .. ".json", json.encode(summary))
	local previous = self.latestId
	self.state.snapshot = { id = id, build_id = self.buildId, revision = self.revision,
		published_at = os.time(), output_revision = build.outputRevision }
	self.state.phase, self.state.last_error = "ready", nil
	self.state.publish_duration_ms = GetTime() - started
	self:WriteState()
	-- A reader that opened an older manifest retries if its generation was retired.
	if self.retired then
		os.remove(folder .. self.retired .. ".xml")
		os.remove(folder .. self.retired .. ".json")
	end
	self.retired, self.latestId = previous, id
	self.publishedSignature = signature(build)
end

function snapshot:Tick(main)
	local build = main.mode == "BUILD" and main.modes.BUILD
	local identity = build and build.savers
	local phase = self.state.phase
	if identity ~= self.identity then
		self.identity = identity
		self.buildSequence = (self.buildSequence or 0) + 1
		self.buildId = session .. "-build-" .. self.buildSequence
		self.state.snapshot, self.publishedSignature, self.observedSignature = nil, nil, nil
		self.state.last_error = nil
	end
	self.state.mode = main.mode
	if not build then
		self.state.phase = "no_build"
	elseif main.newMode or not build.targetVersion or not build.calcsTab or not build.calcsTab.mainOutput or build.buildFlag then
		self.state.phase = "calculating"
	else
		local current = signature(build)
		if not same(current, self.publishedSignature) then
			if not same(current, self.observedSignature) then
				self.observedSignature, self.changedAt = current, GetTime()
			end
			self.state.phase = "changes_pending"
			if not self.state.snapshot or GetTime() - self.changedAt >= 250 then
				self:Publish(build)
			end
		else
			self.state.phase = "ready"
		end
	end
	if phase ~= self.state.phase or GetTime() - (self.lastHeartbeat or 0) >= 2000 then self:WriteState() end
end

function snapshot:Close()
	self.state.phase = "closed"
	self:WriteState()
end

snapshot:WriteState()
return snapshot
