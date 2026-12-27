local json = require("dkjson")
local directory = ...
local pending = directory .. "/request.json"
local processing = directory .. "/processing.json"
local nextCheck = 0
local snapshot = LoadModule("Modules/CodexSnapshot", directory)
local requests = directory .. "/requests/"
MakeDir(requests)

local function readBuild(build, reply)
	local xml = build:SaveDB("Codex build snapshot", true)
	if not xml then
		return reply(nil, "Could not serialize the active build.")
	end
	return reply({ name = build.buildName, xml = xml })
end

local function readCharacter(main, args, reply)
	if type(args.name) ~= "string" or #args.name == 0 or #args.name > 128 or args.name:find("[^%w_%-\128-\255]") then
		return reply(nil, "Enter a PoE2 character name.")
	end
	main.api:DownloadCharacter("poe2", urlEncode(args.name), function(body, err, updateSettings)
		if updateSettings and main.mode == "BUILD" then
			main.modes.BUILD.importTab:SaveApiSettings()
		end
		if err then
			if err == main.api.ERROR_NO_AUTH then
				return reply(nil, "Authorize Path of Exile in PoB's Import/Export tab.")
			elseif err == "Response code: 429" then
				return reply(nil, "PoE API rate limit reached.", tonumber(body))
			end
			return reply(nil, "PoE API character lookup failed.")
		end
		local data = type(body) == "string" and json.decode(body)
		local character = type(data) == "table" and data.character
		if type(character) ~= "table" then
			return reply(nil, "PoE API returned no character data.")
		end
		local result = {
			name = character.name, level = character.level,
			class = character.class, league = character.league,
			fetchedAt = os.time(),
		}
		if args.section == "equipment" then
			result.equipment = character.equipment
			result.jewels = character.jewels
		elseif args.section == "skills" then
			result.skills = character.skills
		elseif args.section == "passives" then
			result.passives = character.passives
		end
		return reply(result)
	end)
end

local function handle(main, request, reply)
	local args = request.args
	if request.action == "read_character" then
		return readCharacter(main, args, reply)
	end
	local build = main.mode == "BUILD" and main.modes.BUILD
	if not build or not build.calcsTab or not build.calcsTab.mainOutput or build.buildFlag then
		return reply(nil, "Open a build in PoB and let its calculations finish.")
	end
	if request.action == "read_build" then
		return readBuild(build, reply)
	elseif request.action == "set_checkbox" then
		local expected, current = request.expected_snapshot, snapshot.state.snapshot
		if request.session_id and (not expected or not current or expected.id ~= current.id
			or snapshot.state.phase ~= "ready") then
			return reply(nil, "The active build changed. Read its snapshot before retrying the edit.")
		end
		if args.build_name ~= build.buildName or main.newMode or main.popups[1] then
			return reply(nil, "The expected build must be active with no dialogs open.")
		end
		if type(args.option) ~= "string" or type(args.enabled) ~= "boolean"
			or not build.configTab:SetCheckbox(args.option, args.enabled) then
			return reply(nil, "Unknown configuration checkbox or invalid value.")
		end
		snapshot.state.phase = "calculating"
		return reply({ name = build.buildName, option = args.option, enabled = args.enabled })
	end
	return reply(nil, "Unknown bridge action.")
end

local bridge = { }

function bridge:Shutdown()
	local ok, err = pcall(snapshot.Close, snapshot)
	if not ok then ConPrintf("Codex bridge shutdown failed: %s", tostring(err)) end
end

local function process(main, pendingPath, processingPath, queuedId)
	if not os.rename(pendingPath, processingPath) then return end
	local file = io.open(processingPath, "rb")
	local raw
	if file then raw = file:read(8193); file:close() end
	os.remove(processingPath)
	if not raw or #raw > 8192 then return end
	local request = json.decode(raw)
	if type(request) ~= "table" or type(request.id) ~= "string" or #request.id ~= 32
		or not request.id:match("^[a-f0-9]+$") or (queuedId and request.id ~= queuedId) or type(request.args) ~= "table"
		or type(request.deadline) ~= "number" or request.deadline <= os.time() then return end
	local started = GetTime()
	local function reply(result, err, retryAt)
		if request.deadline <= os.time() then return end
		local path = queuedId and requests .. request.id .. ".response" or directory .. "/" .. request.id .. ".json"
		local ok, writeError = pcall(snapshot.Write, snapshot, path,
			json.encode({ result = result, error = err, retryAt = retryAt }))
		snapshot.state.last_request = { action = request.action, id = request.id,
			finished_at = os.time(), duration_ms = GetTime() - started, ok = ok and not err }
		if not ok then ConPrintf("Codex bridge response failed: %s", tostring(writeError)) end
		pcall(snapshot.WriteState, snapshot)
	end
	if queuedId and request.session_id ~= snapshot.state.session_id then
		return reply(nil, "PoB restarted. Read the new build snapshot before retrying.")
	end
	local ok, err = pcall(handle, main, request, reply)
	if not ok then
		ConPrintf("Codex bridge request failed: %s", tostring(err))
		reply(nil, "PoB failed to process the request. Check the PoB console.")
	end
end

function bridge:Tick(main)
	local now = GetTime()
	if now < nextCheck then
		return
	end
	nextCheck = now + 200
	local ok, err = pcall(snapshot.Tick, snapshot, main)
	if not ok then
		snapshot.state.phase, snapshot.state.last_error = "snapshot_error", tostring(err)
		snapshot.state.snapshot = nil
		pcall(snapshot.WriteState, snapshot)
		ConPrintf("Codex snapshot failed: %s", tostring(err))
	end
	local search = NewFileSearch(requests .. "*.request")
	local count = 0
	while search and count < 16 do
		local name = search:GetFileName()
		local id = name:match("^([a-f0-9]+)%.request$")
		if id and #id == 32 then process(main, requests .. name, requests .. id .. ".processing", id) end
		count = count + 1
		if not search:NextFile() then break end
	end
	-- Drain requests left by the old adapter; expired edits still cannot execute.
	process(main, pending, processing)
end

return setmetatable(bridge, { __call = bridge.Tick })
