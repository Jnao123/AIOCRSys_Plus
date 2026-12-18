export const ROLE_HOME = Object.freeze({
  student: '/xsd',
  teacher: '/js',
  admin: '/gly'
})

export const getRoleHome = (role) => ROLE_HOME[role] || '/403'
