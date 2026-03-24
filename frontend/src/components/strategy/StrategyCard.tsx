"use client";

import Link from "next/link";
import { Code2, Clock, MoreVertical, Copy, Trash2, Edit } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatDate } from "@/lib/utils";
import type { StrategyListItem } from "@/types/strategy";

interface StrategyCardProps {
  strategy: StrategyListItem;
  onDelete?: (id: string) => void;
  onClone?: (id: string) => void;
}

export function StrategyCard({ strategy, onDelete, onClone }: StrategyCardProps) {
  return (
    <Card className="group hover:border-primary/30 transition-colors">
      <CardHeader className="pb-3">
        <div className="flex items-start justify-between">
          <div className="flex-1">
            <Link href={`/strategies/${strategy.id}`}>
              <CardTitle className="text-base hover:text-primary transition-colors cursor-pointer">
                {strategy.name}
              </CardTitle>
            </Link>
            {strategy.description && (
              <p className="mt-1 text-sm text-muted-foreground line-clamp-2">
                {strategy.description}
              </p>
            )}
          </div>
          <div className="flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
            <Link href={`/strategies/${strategy.id}/edit`}>
              <Button variant="ghost" size="icon" className="h-7 w-7">
                <Edit className="h-3.5 w-3.5" />
              </Button>
            </Link>
            {onClone && (
              <Button variant="ghost" size="icon" className="h-7 w-7" onClick={() => onClone(strategy.id)}>
                <Copy className="h-3.5 w-3.5" />
              </Button>
            )}
            {onDelete && (
              <Button variant="ghost" size="icon" className="h-7 w-7 text-destructive" onClick={() => onDelete(strategy.id)}>
                <Trash2 className="h-3.5 w-3.5" />
              </Button>
            )}
          </div>
        </div>
      </CardHeader>
      <CardContent>
        <div className="flex items-center gap-3 text-xs text-muted-foreground">
          <Badge variant="secondary" className="text-xs">
            <Code2 className="mr-1 h-3 w-3" />
            {strategy.source_type}
          </Badge>
          <span>v{strategy.version}</span>
          <span className="flex items-center gap-1">
            <Clock className="h-3 w-3" />
            {formatDate(strategy.updated_at)}
          </span>
        </div>
      </CardContent>
    </Card>
  );
}
