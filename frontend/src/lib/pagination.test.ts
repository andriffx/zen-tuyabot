import { expect, it } from 'vitest';
import { defaultPageSize, pageCount, pageNumbers } from './pagination';

it('shows 20 items by default and does not add an empty last page', () => {
	expect(defaultPageSize).toBe(20);
	expect(pageCount(40, defaultPageSize)).toBe(2);
	expect(pageCount(41, defaultPageSize)).toBe(3);
	expect(pageCount(0, defaultPageSize)).toBe(1);
});

it('keeps numbered pages compact while preserving the endpoints and current page', () => {
	expect(pageNumbers(1, 3)).toEqual([1, 2, 3]);
	expect(pageNumbers(2, 100)).toEqual([1, 2, 3, 4, 5, '…', 100]);
	expect(pageNumbers(50, 100)).toEqual([1, '…', 49, 50, 51, '…', 100]);
	expect(pageNumbers(100, 100)).toEqual([1, '…', 96, 97, 98, 99, 100]);
});
