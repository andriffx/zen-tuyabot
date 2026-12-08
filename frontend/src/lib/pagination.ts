export const defaultPageSize = 20;

export function pageCount(total: number, pageSize: number): number {
	return Math.max(1, Math.ceil(total / pageSize));
}

export function pageNumbers(page: number, count: number): (number | '…')[] {
	if (count <= 7) return Array.from({ length: count }, (_, index) => index + 1);
	if (page <= 4) return [1, 2, 3, 4, 5, '…', count];
	if (page >= count - 3) return [1, '…', count - 4, count - 3, count - 2, count - 1, count];
	return [1, '…', page - 1, page, page + 1, '…', count];
}
