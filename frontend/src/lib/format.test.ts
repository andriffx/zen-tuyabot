import { describe, expect, it } from 'vitest';
import { format } from './format';

describe('format', () => {
	it('formats readings with their unit', () => {
		expect(format.watts(12.34)).toBe('12.3 W');
		expect(format.watts(0)).toBe('0.0 W');
		expect(format.watts(null)).toBe('--');
		expect(format.volts(220.7)).toBe('220,7 V');
		expect(format.volts(227)).toBe('227 V');
		expect(format.amps(0.456)).toBe('0.456 A');
		expect(format.amps(0.004)).toBe('0.004 A');
		expect(format.amps(0)).toBe('0.000 A');
	});

	it('formats ages in English', () => {
		expect(format.age(5)).toBe('5 seconds ago');
		expect(format.age(120)).toBe('2 minutes ago');
		expect(format.age(7200)).toBe('2 hours ago');
		expect(format.age(172800)).toBe('2 days ago');
		expect(format.age(null)).toBe('No data yet');
	});

	it('formats bytes', () => {
		expect(format.bytes(512)).toBe('512 B');
		expect(format.bytes(2048)).toBe('2.0 KB');
		expect(format.bytes(5 * 1024 * 1024)).toBe('5.0 MB');
	});
});
