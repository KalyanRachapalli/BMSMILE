import {describe,it,expect} from 'vitest'
import {normalizeInstitutionalId,validInstitutionalId,validUsn} from './institutional-id'

describe('institutional ID validation',()=>{
 it.each(['1BY24CS121','1TD24CS324','1teai25cs135','1TE25AI135','1by23me001','1td24cv000','1BY25CB999','1TE26EC045','1By22Is078','1TD19EE010','1BY24CS000','1BY24CS999'])('accepts %s',value=>expect(validUsn(value)).toBe(true))
 it.each(['','2BY24CS121','1AB24CS121','1BY2024CS121','1BY2ACS121','1BY24C121','1BY24C1121','1BY24CS12','1BY24CS1000','1BY24CSABC','1BY 24CS121','1BY24CS121@'])('rejects %s',value=>expect(validUsn(value)).toBe(false))
 it('normalizes while preserving leading zeroes',()=>expect(normalizeInstitutionalId('  1by24cs001 ')).toBe('1BY24CS001'))
 it('preserves legacy employee formats for faculty and staff only',()=>{
  expect(validInstitutionalId('emp_0042','staff')).toBe(true)
  expect(validInstitutionalId('emp_0042','student')).toBe(false)
  expect(validInstitutionalId('emp_0042',null)).toBe(true)
  expect(validInstitutionalId('2BY24CS121','staff')).toBe(false)
 })
 it('keeps synthetic fixture IDs limited to demo mode',()=>{
  expect(validInstitutionalId('SYNTHETIC2','student',true)).toBe(true)
  expect(validInstitutionalId('SYNTHETIC2','student',false)).toBe(false)
 })
})
