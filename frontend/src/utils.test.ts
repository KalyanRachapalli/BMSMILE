import {describe,expect,it} from 'vitest'
import {bookingTab,clock,consentSummary,inputClock,minutes,money,nextDay} from './utils'
describe('campus route formatting',()=>{
 it('treats midnight end as 1440 while preserving midnight start',()=>{expect(minutes('00:00',true)).toBe(1440);expect(minutes('00:00')).toBe(0);expect(inputClock(1440)).toBe('00:00');expect(clock(1440)).toBe('24:00')})
 it('advances civil dates across month and year boundaries',()=>{expect(nextDay('2026-12-31')).toBe('2027-01-01');expect(nextDay('2028-02-28')).toBe('2028-02-29')})
 it('displays integer paise as rupees',()=>{expect(money(12345)).toContain('123.45');expect(money(0)).toBe('₹0')})
 it('requires an allowed booking state and affirmative consent visibility',()=>{expect(consentSummary('requested',true)).toBe(false);expect(consentSummary('confirmed',false)).toBe(false);expect(consentSummary('boarded',true)).toBe(true)})
 it('places active bookings in upcoming and unresolved terminal journeys in Past',()=>{expect(bookingTab('confirmed')).toBe('upcoming');expect(bookingTab('boarded')).toBe('upcoming');expect(bookingTab('requested')).toBe('requests');expect(bookingTab('expired_unresolved')).toBe('history');expect(bookingTab('completed_unverified')).toBe('history')})
})

