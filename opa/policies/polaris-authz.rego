package polaris.authz

import rego.v1

default allow := false

keycloak_root_principals := {"admin-cli"}

allow if {
	print("---------------- principal: ", input.actor.principal)
	print("---------------- roles: ", input.actor.roles)
	print("---------------- action: ", input.action)
	some role in input.actor.roles
	role in keycloak_root_principals
	# Uncomment following line to test if user can interact with table
	# input.action != "LOAD_TABLE_WITH_WRITE_DELEGATION"
}
