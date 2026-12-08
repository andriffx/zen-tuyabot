import { describe, expect, it } from 'vitest';
import { audit, describeActivity } from './log-table';

describe('describeActivity', () => {
	const row = {
		device_name: 'air', device_label: 'Air', action: 'turn_on', status: 'success',
		actor: 'bot', actor_label: 'AndriTech', user_id: 123
	};

	it('shows the device, action, user and channel', () => {
		expect(describeActivity(row)).toMatchObject({
			title: 'Air - Dinyalakan', user: 'AndriTech', source: 'Telegram Bot', statusVariant: 'success'
		});
		expect(describeActivity({ ...row, actor: 'ui', action: 'turn_off' })).toMatchObject({
			title: 'Air - Dimatikan', source: 'Web'
		});
	});

	it('keeps failures and unknown user names clear', () => {
		expect(describeActivity({ ...row, status: 'failed', actor_label: null })).toMatchObject({
			title: 'Air - Gagal dinyalakan', user: 'Telegram ID 123', statusVariant: 'destructive'
		});
		expect(describeActivity({ ...row, actor: 'system', action: 'watchdog_off', actor_label: null, user_id: null })).toMatchObject({
			title: 'Air - Dimatikan otomatis', user: 'Watchdog', source: 'System'
		});
	});
});

describe('audit.filters', () => {
	it('omits empty values and encodes the rest', () => {
		const params = audit.filters({
			result: 'denied',
			action: 'access.denied',
			actor_kind: '',
			limit: 50
		});
		expect(params.has('actor_kind')).toBe(false);
		expect(params.get('action')).toBe('access.denied');
		expect(params.get('result')).toBe('denied');
		expect(params.get('limit')).toBe('50');
	});

	it('keeps a date range', () => {
		const params = audit.filters({ since: '2026-11-01 00:00:00', until: '2026-11-18 23:59:59' });
		expect(params.get('since')).toBe('2026-11-01 00:00:00');
		expect(params.get('until')).toBe('2026-11-18 23:59:59');
	});
});
