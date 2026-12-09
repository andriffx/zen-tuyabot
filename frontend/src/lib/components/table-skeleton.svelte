<script lang="ts">
	import { Skeleton } from '#lib/components/ui/skeleton';
	import {
		Table, TableBody, TableCell, TableHead, TableHeader, TableRow
	} from '#lib/components/ui/table';

	let { columns, rows = 5 }: {
		columns: { label: string; class?: string }[];
		rows?: number;
	} = $props();
</script>

<div role="status" class="overflow-x-auto rounded-md border">
	<span class="sr-only">Loading table</span>
	<div aria-hidden="true">
		<Table>
			<TableHeader>
				<TableRow>
					{#each columns as column}
						<TableHead class={column.class}>{column.label}</TableHead>
					{/each}
				</TableRow>
			</TableHeader>
			<TableBody>
				{#each Array(rows) as _}
					<TableRow>
						{#each columns as column}
							<TableCell class={column.class}>
								<Skeleton class="inline-block h-4 w-16 max-w-full align-middle" />
							</TableCell>
						{/each}
					</TableRow>
				{/each}
			</TableBody>
		</Table>
	</div>
</div>
