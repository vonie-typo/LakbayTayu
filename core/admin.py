from django.contrib import admin

from .models import (Booking, Destination, Expense, PackingItem, TravelTip, ItineraryItem, SavedDestination, TravelerProfile, Trip, TripMember)


class ItemInline(admin.TabularInline):
    model = ItineraryItem
    extra = 0


class BookingInline(admin.TabularInline):
    model = Booking
    extra = 0


@admin.register(Destination)
class DestinationAdmin(admin.ModelAdmin):
    list_display = ('name', 'place', 'category', 'status', 'popular_rank')
    list_filter = ('status', 'category')
    list_editable = ('status',)
    search_fields = ('name', 'place', 'key')


@admin.register(TravelTip)
class TravelTipAdmin(admin.ModelAdmin):
    list_display = ('tag', 'text', 'status')
    list_filter = ('status',)
    list_editable = ('status',)


@admin.register(PackingItem)
class PackingItemAdmin(admin.ModelAdmin):
    list_display = ('label', 'status')
    list_filter = ('status',)
    list_editable = ('status',)


@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
    list_display = ('name', 'user', 'destination', 'start_date', 'end_date', 'travelers', 'budget')
    list_filter = ('destination',)
    search_fields = ('name', 'destination', 'user__username')
    inlines = [ItemInline, BookingInline]


@admin.register(SavedDestination)
class SavedDestinationAdmin(admin.ModelAdmin):
    list_display = ('user', 'key', 'saved_at')
    search_fields = ('key', 'user__username')


@admin.register(TravelerProfile)
class TravelerProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'home_city', 'pace', 'budget_limit')
    search_fields = ('user__username', 'home_city')


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ('description', 'trip', 'category', 'estimated', 'actual')
    list_filter = ('category',)


admin.site.register(TripMember)
