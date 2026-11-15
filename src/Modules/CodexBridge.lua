local json = require("dkjson")
local directory = ...
local pending = directory .. "/request.json"
local processing = directory .. "/processing.json"
local nextCheck = 0

local function readBuild(build, reply)
	local xml = build:SaveDB("Codex build snapshot")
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
		if args.build_name ~= build.buildName or main.newMode or main.popups[1] then
			return reply(nil, "The expected build must be active with no dialogs open.")
		end
		if type(args.option) ~= "string" or type(args.enabled) ~= "boolean"
			or not build.configTab:SetCheckbox(args.option, args.enabled) then
			return reply(nil, "Unknown configuration checkbox or invalid value.")
		end
		return reply({ name = build.buildName, option = args.option, enabled = args.enabled })
	end
	return reply(nil, "Unknown bridge action.")
end

return function(main)
	local now = GetTime()
	if now < nextCheck then
		return
	end
	nextCheck = now + 200
	if not os.rename(pending, processing) then
		return
	end
	local file = io.open(processing, "rb")
	local raw
	if file then
		raw = file:read(8193)
		file:close()
	end
	os.remove(processing)
	if not raw or #raw > 8192 then
		return
	end
	local request = json.decode(raw)
	if type(request) ~= "table" or type(request.id) ~= "string" or #request.id ~= 32
		or not request.id:match("^[a-f0-9]+$") or type(request.args) ~= "table"
		or type(request.deadline) ~= "number" or request.deadline <= os.time() then
		return
	end

	local function reply(result, err, retryAt)
		if request.deadline <= os.time() then
			return
		end
		local path = directory .. "/" .. request.id
		local ok, encoded = pcall(json.encode, { result = result, error = err, retryAt = retryAt })
		if not ok then
			encoded = '{"error":"Could not encode the PoB response."}'
		end
		local response = io.open(path .. ".tmp", "wb")
		if response then
			response:write(encoded)
			response:close()
			os.rename(path .. ".tmp", path .. ".json")
		end
	end

	local ok, err = pcall(handle, main, request, reply)
	if not ok then
		ConPrintf("Codex bridge request failed: %s", tostring(err))
		reply(nil, "PoB failed to process the request. Check the PoB console.")
	end
end
