// Members share a department room; unassigned staff retain their existing room.
export function departmentRooms(bots) {
  const rooms = new Map();
  for (const bot of bots) {
    const key = bot.department ? 'dept:' + bot.department.id : 'bot:' + bot.id;
    if (!rooms.has(key)) rooms.set(key, { ...bot, name: bot.department?.name || bot.name, staffList: [] });
    bot.staffList.forEach((s, k) => rooms.get(key).staffList.push({ ...s, _bot: bot, _real: k == 0 }));
  }
  return [...rooms.values()];
}
