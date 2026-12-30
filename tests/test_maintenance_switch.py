"""The automatic maintenance page, against a pretend Render: no key or network."""
import contextlib
import importlib.util
import io
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('maintenance_switch', Path(__file__).resolve().parents[1]/'maintenance-switch.py')
switch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(switch)

PAGE = 'https://maintenance.example'
ENV = dict(SITE_SERVICE_ID='srv-x', RENDER_SERVICE_ID='crn-this-job', RENDER_API_KEY='secret-key', PUBLIC_BASE_URL='https://site.example',
           PRIVATE_BASE_URL='http://site:10000', MAINTENANCE_SWITCH='on')


class Fake(switch.Site):
    """timeline holds (deploy status, server answers) for each look at the deploys; the last one stays."""
    def __init__(self, timeline, enabled=False, uri=PAGE, private=True, **env):
        super().__init__(ENV | env)
        self.timeline, self.mode, self.reachable = list(timeline), dict(enabled=enabled, uri=uri), private
        self.up, self.changes = self.timeline[0][1], []

    def api(self, path='', body=None):
        if body:
            self.mode = body['serviceDetails']['maintenanceMode']
            self.changes.append(self.mode['enabled'])
        elif path:
            status, self.up = self.timeline.pop(0) if len(self.timeline) > 1 else self.timeline[0]
            return [dict(deploy=dict(status=status)), dict(deploy=dict(status='deactivated'))]
        return dict(serviceDetails=dict(maintenanceMode=dict(self.mode)))

    def healthy(self, base):
        if base == self.public:
            return self.up and not self.mode['enabled']
        return self.up and self.reachable


class MaintenanceSwitchTests(unittest.TestCase):
    def run_switch(self, site):
        now = [0]
        self.out = io.StringIO()
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.out):
            return switch.main(site=site, sleep=lambda s: now.__setitem__(0, now[0]+s), clock=lambda: now[0])

    def test_it_watches_the_site_and_not_its_own_job(self):
        self.assertEqual(switch.Site(ENV).service, 'srv-x')

    def test_running_site_is_left_alone(self):
        site = Fake([('live', True)])
        self.assertEqual((self.run_switch(site), site.changes), (0, []))

    def test_page_covers_only_the_swap_of_an_update(self):
        site = Fake([('build_in_progress', True), ('build_in_progress', True), ('update_in_progress', True),
                     ('update_in_progress', False), ('live', False), ('live', True)])
        self.assertEqual((self.run_switch(site), site.changes), (0, [True, False]))
        self.assertEqual(site.mode, dict(enabled=False, uri=PAGE))

    def test_server_stopping_between_the_two_checks_does_not_delay_the_page(self):
        # The public check answered, then the server stopped before the private one.
        for timeline in ([('build_in_progress', True), ('update_in_progress', True), ('live', True)],
                         [('update_in_progress', True), ('live', True)]):
            site, answers = Fake(timeline), []
            real = site.healthy

            def healthy(base):
                if site.timeline[0][0] == 'live' and not site.changes and len(answers) < 2:
                    answers.append(base == site.public)
                    return answers[-1]
                return real(base)
            site.healthy = healthy
            self.assertEqual((self.run_switch(site), site.changes), (0, [True, False]))

    def test_failed_build_never_shows_the_page(self):
        site = Fake([('build_in_progress', True), ('build_failed', True)])
        self.run_switch(site)
        self.assertEqual(site.changes, [])

    def test_crash_shows_the_page_until_the_server_answers(self):
        site = Fake([('live', False), ('live', False), ('live', True)])
        self.run_switch(site)
        self.assertEqual(site.changes, [True, False])

    def test_long_crash_ends_the_run_and_a_later_run_removes_the_page(self):
        site = Fake([('live', False)])
        self.run_switch(site)
        self.assertEqual(site.changes, [True])
        site.timeline = [('live', True)]
        self.run_switch(site)
        self.assertEqual(site.changes, [True, False])

    def test_page_switched_on_by_hand_stays(self):
        for timeline in ([('live', True)], [('update_in_progress', True), ('live', True)]):
            site = Fake(timeline, enabled=True)
            self.run_switch(site)
            self.assertEqual(site.changes, [])

    def test_unreachable_private_address_never_traps_the_page_on(self):
        site = Fake([('update_in_progress', True)], private=False)
        self.assertEqual((self.run_switch(site), site.changes), (1, []))

    def test_trial_reports_without_changing(self):
        site = Fake([('live', False)], MAINTENANCE_SWITCH='')
        self.assertEqual((self.run_switch(site), site.changes), (0, []))
        self.assertIn('trial', self.out.getvalue())

    def test_failures_never_print_the_key(self):
        site = Fake([('live', True)])
        site.api = lambda *a, **k: (_ for _ in ()).throw(OSError('Bearer secret-key'))
        self.assertEqual(self.run_switch(site), 1)
        self.assertNotIn('secret-key', self.out.getvalue())
        with contextlib.redirect_stderr(self.out):
            self.assertEqual(switch.main(env=dict(MAINTENANCE_SWITCH='on')), 1)

    def test_trial_waits_quietly_for_its_key(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(switch.main(env={}), 0)
        self.assertIn('waiting for RENDER_API_KEY', out.getvalue())


if __name__ == '__main__':
    unittest.main()
