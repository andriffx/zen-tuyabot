import { describe, expect, it } from 'vitest';
import type { Device, StreamDevice } from '#lib/api/types';
import { devices } from './devices';

const base: Device = {
	id: 1,
	name: 'pompa',
	label: 'Pompa',
	type: 'plug',
	ip: '10.0.0.5',
	version: 3.5,
	dps: { switch: 1 },
	features: {},
	access_roles: [],
	is_active: true,
	sort_order: 0,
	last_seen_at: null,
	last_error: null,
	has_local_key: true,
	telegram_icon: null,
	description: null,
	watchdog_role_ids: null,
	watchdog_settings: {
		idle_watt: 200, check_minutes: 3, max_minutes: 30, sample_count: 3, sample_delay_seconds: 2
	},
	watchdog_will_arm: false
};

const live: StreamDevice = {
	id: 1,
	name: 'pompa',
	label: 'Pompa',
	online: true,
	switch_on: true,
	power_w: 99,
	voltage_v: 220,
	current_a: 0.4,
	age_seconds: 2
};

describe('devices helper', () => {
	it('explains an unreachable device without echoing the raw backend text', () => {
		expect(devices.statusText({ success: false, online: false })).toBe(
			'Device is not responding. Check its IP address and local key.'
		);
		expect(devices.statusText({ success: true, online: true })).toBe('');
	});

	it('merges live stream data by id', () => {
		const merged = devices.mergeStream([base], { 1: live });
		expect(merged[0].live?.power_w).toBe(99);
		expect(devices.onlineOf(merged[0])).toBe(true);
		expect(devices.switchOf(merged[0])).toBe(true);
	});

	it('reports a device with no live data as offline, not unknown', () => {
		const merged = devices.mergeStream([base], {});
		expect(merged[0].live).toBeNull();
		expect(devices.onlineOf(merged[0])).toBe(false);
		expect(devices.switchOf(merged[0])).toBeNull();
	});

	it('asks for confirmation only when turning on will arm the watchdog', () => {
		expect(devices.requiresConfirm({ watchdog_will_arm: true }, true)).toBe(true);
		expect(devices.requiresConfirm({ watchdog_will_arm: false }, true)).toBe(false);
		expect(devices.requiresConfirm({ watchdog_will_arm: true }, false)).toBe(false);
	});

	it('reports missing required fields before sending', () => {
		expect(devices.validation({ name: '', tuya_id: '', local_key: '' })).toEqual([
			{ key: 'name', message: 'Name is required' },
			{ key: 'tuya_id', message: 'Tuya ID is required' },
			{ key: 'local_key', message: 'Local key is required' }
		]);
	});

	it('rejects an invalid name slug', () => {
		expect(devices.validation({ name: 'Pompa Air', tuya_id: 'x', local_key: 'k' })).toContainEqual({
			key: 'name',
			message: 'Use lowercase letters, numbers, hyphens, or underscores'
		});
	});

	it('does not require identity fields when editing', () => {
		expect(devices.validation({ label: 'Baru' }, { editing: true })).toEqual([]);
	});

	it('rejects non-integer DP indices', () => {
		expect(devices.validation({ dps: { switch: 1.5 } }, { editing: true })).toEqual([
			{ key: 'dps', message: 'DP for switch must be a non-negative integer' }
		]);
	});

	it('rejects a non-numeric version', () => {
		expect(
			devices.validation({ version: Number('abc') }, { editing: true })
		).toContainEqual({ key: 'version', message: 'Version must be a number' });
	});
});
