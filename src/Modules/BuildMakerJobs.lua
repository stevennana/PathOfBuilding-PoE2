-- Isolated desktop jobs. The packaged worker contains its own Python runtime.
local json = require("dkjson")
local jobs = { }
local sequence = 0

local function write(path, text)
	local file, err = io.open(path, "wb")
	if not file then return nil, err end
	file:write(text)
	file:close()
	return true
end

local function read(path)
	local file = io.open(path, "rb")
	if not file then return end
	local text = file:read("*a")
	file:close()
	return json.decode(text)
end

local function windows()
	local ffi = require("ffi")
	if ffi.os ~= "Windows" then return nil, "Build Maker desktop jobs currently require Windows." end
	if not pcall(ffi.typeof, "BM_STARTUP") then ffi.cdef[[
		typedef struct { unsigned long cb; wchar_t *r1; wchar_t *desktop; wchar_t *title;
			unsigned long x,y,xs,ys,xc,yc,fill,flags; unsigned short show,reserved;
			unsigned char *r2; void *inHandle; void *outHandle; void *errHandle; } BM_STARTUP;
		typedef struct { void *process; void *thread; unsigned long pid; unsigned long tid; } BM_PROCESS;
		int __stdcall CreateProcessW(const wchar_t*, wchar_t*, void*, void*, int, unsigned long,
			void*, const wchar_t*, BM_STARTUP*, BM_PROCESS*);
		int __stdcall MultiByteToWideChar(unsigned int, unsigned long, const char*, int, wchar_t*, int);
		int __stdcall GetExitCodeProcess(void*, unsigned long*);
		int __stdcall CloseHandle(void*);
		void* __stdcall CreateFileW(const wchar_t*, unsigned long, unsigned long, void*, unsigned long, unsigned long, void*);
		int __stdcall WriteFile(void*, const char*, unsigned long, unsigned long*, void*);
		int __stdcall FlushFileBuffers(void*);
		int __stdcall MoveFileW(const wchar_t*, const wchar_t*);
		int __stdcall DeleteFileW(const wchar_t*);
		unsigned long __stdcall GetLastError(void);
		unsigned long __stdcall GetCurrentProcessId(void);
	]] end
	local api = ffi.load("kernel32")
	local function wide(text)
		local size = api.MultiByteToWideChar(65001, 0, text, -1, nil, 0)
		local buffer = ffi.new("wchar_t[?]", size)
		api.MultiByteToWideChar(65001, 0, text, -1, buffer, size)
		return buffer
	end
	return { ffi = ffi, api = api, wide = wide }
end

function jobs.saveNew(path, xml)
	local system, err = windows()
	if not system then return nil, err end
	local api, ffi = system.api, system.ffi
	sequence = sequence + 1
	local temporary = path .. ".pob-" .. tonumber(api.GetCurrentProcessId()) .. "-" .. sequence .. ".tmp"
	local handle = api.CreateFileW(system.wide(temporary), 0x40000000, 0, nil, 1, 128, nil)
	if handle == ffi.cast("void*", -1) then return nil, "Could not create the build. Check the selected folder." end
	local written = ffi.new("unsigned long[1]")
	local ok = api.WriteFile(handle, xml, #xml, written, nil) ~= 0 and written[0] == #xml
	if ok then ok = api.FlushFileBuffers(handle) ~= 0 end
	api.CloseHandle(handle)
	if ok then
		ok = api.MoveFileW(system.wide(temporary), system.wide(path)) ~= 0
		if ok then return true end
		err = tonumber(api.GetLastError())
	end
	api.DeleteFileW(system.wide(temporary))
	return nil, (err == 80 or err == 183)
		and "That name already exists. Choose another name." or "Could not finish saving. Check the folder and free disk space."
end

function jobs.start(arguments, currentXML)
	local worker = GetScriptPath() .. "/../runtime/BuildMakerWorker.exe"
	local file = io.open(worker, "rb")
	if not file then return nil, "The Build Maker component is missing. Rebuild or reinstall the desktop package." end
	file:close()
	local system, err = windows()
	if not system then return nil, err end
	local base = main.userPath .. "BuildMaker"
	sequence = sequence + 1
	local directory = base .. "/" .. os.time() .. "-" .. GetTime() .. "-" .. sequence
	MakeDir(base)
	MakeDir(directory)
	local ok, writeErr = write(directory .. "/request.json", json.encode({ arguments = arguments, current_xml = currentXML }))
	if not ok then return nil, "Could not create the Build Maker request: " .. tostring(writeErr) end
	local startup, process = system.ffi.new("BM_STARTUP"), system.ffi.new("BM_PROCESS")
	startup.cb = system.ffi.sizeof(startup)
	local command = system.wide('"' .. worker .. '" --gui-job "' .. directory .. '"')
	ok = system.api.CreateProcessW(system.wide(worker), command, nil, nil, 0, 0x08000000,
		nil, system.wide(GetScriptPath()), startup, process)
	if ok == 0 then return nil, "Could not start Build Maker. Check that the desktop component can run." end
	system.api.CloseHandle(process.thread)
	return { directory = directory, system = system, handle = process.process, started = GetTime() }
end

function jobs.cancel(job)
	if job then write(job.directory .. "/cancel", "cancel") end
end

function jobs.close(job)
	if job and job.handle then
		job.system.api.CloseHandle(job.handle)
		job.handle = nil
	end
end

function jobs.poll(job)
	local result = read(job.directory .. "/result.json")
	if result then
		jobs.close(job)
		return result, read(job.directory .. "/progress.json")
	end
	local code = job.system.ffi.new("unsigned long[1]")
	if job.handle and job.system.api.GetExitCodeProcess(job.handle, code) ~= 0 and code[0] ~= 259 then
		jobs.close(job)
		return { ok = false, error = "Build Maker stopped before returning a result. Please try again." }
	end
	return nil, read(job.directory .. "/progress.json")
end

return jobs
