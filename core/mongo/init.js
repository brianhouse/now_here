const password = crypto.randomBytes(24).toString('hex')
fs.rmSync('/data/configdb/mongot', { force: true })
fs.writeFileSync('/data/configdb/mongot', password, { mode: 0o400 })
db.getSiblingDB('admin').createUser({
  user: 'mongot', pwd: password, roles: ['searchCoordinator']
})
