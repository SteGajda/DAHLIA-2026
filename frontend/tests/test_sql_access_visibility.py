"""Only basic USER loses the SQL section; USER+ keeps its SQL capability."""
import asyncio
from types import SimpleNamespace

import pytest

from dahlia.app.components.database_access import render_database_access
from test_predefined_sets_load import simulation


@pytest.mark.parametrize('role', ['USER', 'USER_PLUS', 'RESEARCHER', 'DEVELOPER'])
def test_sql_access_visibility_by_role(role):
    async def scenario():
        ctrl = SimpleNamespace(current_user={'role': role, 'user_id': 7, 'is_email_verified': True}, is_online=True)
        async with simulation(lambda: render_database_access(ctrl)) as user:
            await user.open('/')
            if role == 'USER':
                await user.should_not_see('Database access (SSMS)')
                await user.should_not_see('Show SQL connection details')
                await user.should_not_see('Activate / reset SQL access')
            else:
                await user.should_see('Database access (SSMS)')
                await user.should_see('Show SQL connection details')
                await user.should_see('Activate / reset SQL access')
    asyncio.run(scenario())
