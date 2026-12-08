<script lang="ts" generics="T">
	import { Button } from '#lib/components/ui/button';
	import PageControls from '#lib/components/page-controls.svelte';
	import { Skeleton } from '#lib/components/ui/skeleton';
	import {
		Table,
		TableBody,
		TableCell,
		TableHead,
		TableHeader,
		TableRow
	} from '#lib/components/ui/table';
	import type { LogFetcher } from '#lib/log-table';
	import { defaultPageSize, pageCount } from '#lib/pagination';
	import { untrack, type Snippet } from 'svelte';
	import { RefreshCw } from '@lucide/svelte';

	let {
		fetcher,
		columns,
		deviceId = $bindable<number | null>(null),
		filterKey = '',
		emptyText = 'No data yet.',
		renderCell
	}: {
		fetcher: LogFetcher<T>;
		columns: { key: string; label: string; class?: string }[];
		deviceId?: number | null;
		filterKey?: string;
		emptyText?: string;
		renderCell: Snippet<[{ row: T & Record<string, unknown>; column: string }]>;
	} = $props();

	let items = $state<T[]>([]);
	let loading = $state(true);
	let error = $state<string | null>(null);
	let total = $state(0);
	let page = $state(1);
	let pageSize = $state(defaultPageSize);
	let requestSeq = 0;

	async function load() {
		const seq = ++requestSeq;
		loading = true;
		error = null;
		try {
			const response = await fetcher({
				limit: pageSize,
				offset: (page - 1) * pageSize,
				...(deviceId !== null ? { deviceId } : {})
			});
			if (seq !== requestSeq) return;
			total = response.total;
			const lastPage = pageCount(total, pageSize);
			if (page > lastPage) {
				page = lastPage;
				void load();
				return;
			}
			items = response.items;
		} catch (failure) {
			if (seq !== requestSeq) return;
			error = failure instanceof Error ? failure.message : 'Could not load data';
			items = [];
			total = 0;
		} finally {
			if (seq === requestSeq) loading = false;
		}
	}

	function goToPage(next: number) {
		if (next === page) return;
		page = next;
		void load();
	}

	function changePageSize(next: number) {
		if (next === pageSize) return;
		pageSize = next;
		page = 1;
		void load();
	}

	// Page changes load on demand. Only filters reset the page in this effect.
	$effect(() => {
		void deviceId;
		void filterKey;
		untrack(() => {
			page = 1;
			void load();
		});
	});

	export function reload() {
		return load();
	}
</script>

<div class="space-y-3">
	<div class="flex justify-end">
		<Button variant="outline" size="sm" onclick={load} disabled={loading}>
			<RefreshCw class="size-4" />
			Refresh
		</Button>
	</div>

	{#if error}
		<div class="rounded-md border border-destructive/40 bg-destructive/5 p-3 text-sm">
			{error}
			<Button variant="link" size="sm" onclick={load}>Try again</Button>
		</div>
	{:else if loading && items.length === 0}
		<Skeleton class="h-48 w-full rounded-xl" />
	{:else if items.length === 0}
		<div class="rounded-lg border border-dashed p-10 text-center text-sm text-muted-foreground">
			{emptyText}
		</div>
	{:else}
		<div class="overflow-x-auto rounded-md border">
			<Table>
				<TableHeader>
					<TableRow>
						{#each columns as column (column.key)}
							<TableHead class={column.class}>{column.label}</TableHead>
						{/each}
					</TableRow>
				</TableHeader>
				<TableBody>
					{#each items as row, index (index)}
						<TableRow>
							{#each columns as column (column.key)}
								<TableCell class={column.class}>
									{@render renderCell({ row: row as T & Record<string, unknown>, column: column.key })}
								</TableCell>
							{/each}
						</TableRow>
					{/each}
				</TableBody>
			</Table>
		</div>

		<PageControls {total} {page} {pageSize} disabled={loading} onPageChange={goToPage} onPageSizeChange={changePageSize} />
	{/if}
</div>
