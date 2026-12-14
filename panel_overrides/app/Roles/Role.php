<?php

namespace Pterodactyl\Roles;

use Pterodactyl\Models\User;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;
use Illuminate\Database\Eloquent\Relations\HasMany;

/**
 * A staff role. Users get one through users.staff_role_id; root admins stay above every role.
 *
 * @property int $id
 * @property string $name
 * @property string $alias
 * @property int $rank
 * @property int|null $parent_id
 * @property bool $is_system
 * @property string[] $permissions
 */
class Role extends Model
{
    public const OWNER_ALIAS = 'owner';
    public const CO_OWNER_ALIAS = 'co-owner';
    public const ADMINISTRATOR_ALIAS = 'administrator';
    public const FREESIR_ALIAS = 'freesir';

    protected $table = 'staff_roles';

    protected $fillable = ['name', 'alias', 'rank', 'parent_id', 'is_system', 'permissions'];

    protected $casts = [
        'rank' => 'integer',
        'parent_id' => 'integer',
        'is_system' => 'boolean',
        'permissions' => 'array',
    ];

    public function users(): HasMany
    {
        return $this->hasMany(User::class, 'staff_role_id');
    }

    public function parent(): BelongsTo
    {
        return $this->belongsTo(self::class, 'parent_id');
    }

    public function children(): HasMany
    {
        return $this->hasMany(self::class, 'parent_id');
    }

    public function isOwner(): bool
    {
        return $this->alias === self::OWNER_ALIAS;
    }

    public function isCoOwner(): bool
    {
        return $this->alias === self::CO_OWNER_ALIAS;
    }

    public function isAdministrator(): bool
    {
        return $this->alias === self::ADMINISTRATOR_ALIAS;
    }

    public function isFreesir(): bool
    {
        return $this->alias === self::FREESIR_ALIAS;
    }

    public function isProtected(): bool
    {
        return $this->is_system || $this->isOwner() || $this->isCoOwner() || $this->isAdministrator();
    }

    public function scopeVisibleTo(Builder $query, User $actor): Builder
    {
        if (Staff::isAdministrator($actor)) {
            return $query;
        }

        $role = Staff::role($actor);
        if (!$role) {
            return $query->whereRaw('1 = 0');
        }

        return $query->where(function (Builder $query) use ($role) {
            $query->where('rank', '<', $role->rank)
                ->orWhere('id', $role->id);
        });
    }
}
