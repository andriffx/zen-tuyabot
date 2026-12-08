<script lang="ts">
	import { Button } from '#lib/components/ui/button';
	import {
		Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue
	} from '#lib/components/ui/select';
	import { pageCount, pageNumbers } from '#lib/pagination';

	let { total, page, pageSize, disabled = false, onPageChange, onPageSizeChange }: {
		total: number;
		page: number;
		pageSize: number;
		disabled?: boolean;
		onPageChange: (page: number) => void;
		onPageSizeChange: (pageSize: number) => void;
	} = $props();

	const sizes = [20, 30, 50, 100].map((size) => ({ value: String(size), label: String(size) }));
	const count = $derived(pageCount(total, pageSize));
	const pages = $derived(pageNumbers(page, count));
</script>

<div class="flex flex-wrap items-center justify-between gap-3">
	<div class="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm text-muted-foreground">
		<span>Items per page</span>
		<Select type="single" items={sizes} value={String(pageSize)} {disabled}
			onValueChange={(next) => { if (next) onPageSizeChange(Number(next)); }}>
			<SelectTrigger size="sm" aria-label="Items per page">
				<SelectValue />
			</SelectTrigger>
			<SelectContent>
				<SelectGroup>
					{#each sizes as size (size.value)}
						<SelectItem value={size.value} label={size.label}>{size.label}</SelectItem>
					{/each}
				</SelectGroup>
			</SelectContent>
		</Select>
		<span aria-live="polite">
			{#if disabled}Loading…{:else}{(page - 1) * pageSize + 1}–{Math.min(page * pageSize, total)} of {total}{/if}
		</span>
	</div>

	{#if count > 1}
		<nav aria-label="Pagination" class="flex flex-wrap items-center gap-1">
			{#each pages as item}
				{#if item === '…'}
					<span class="px-1 text-muted-foreground" aria-hidden="true">…</span>
				{:else}
					<Button
						size="sm"
						class="min-w-8 tabular-nums"
						variant={item === page ? 'default' : 'outline'}
						aria-label={`Page ${item}`}
						aria-current={item === page ? 'page' : undefined}
						{disabled}
						onclick={() => onPageChange(item)}
					>{item}</Button>
				{/if}
			{/each}
		</nav>
	{/if}
</div>
