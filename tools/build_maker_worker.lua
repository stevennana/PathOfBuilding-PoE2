package.path = "../runtime/lua/?.lua;../runtime/lua/?/init.lua;" .. package.path
package.cpath = "../runtime/?.dll;" .. package.cpath

local json = require("dkjson")
arg = { }

-- Keep the calculation output separate from PoB startup logs.
function print(...)
	local values = { }
	for index = 1, select("#", ...) do
		values[index] = tostring(select(index, ...))
	end
	io.stderr:write(table.concat(values, "\t"), "\n")
end

local function run()
	local request, _, err = json.decode(io.read("*a"), 1, json.null)
	assert(request, err)
	dofile("HeadlessWrapper.lua")
	assert(newBuild, "PoB could not start.")
	main.disableDevAutoSave = true
	return LoadModule("Modules/BuildMaker").run(request.action, request.arguments)
end

local ok, result = pcall(run)
io.write(json.encode(ok and { result = result } or { error = tostring(result) }))
