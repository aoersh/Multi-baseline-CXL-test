local s, e = tonumber(ARGV[1]), tonumber(ARGV[2])
local v = string.rep('x', tonumber(ARGV[3]))
for i = s, e - 1 do redis.call('SET', string.format('key:%012d', i), v) end
return e - s
