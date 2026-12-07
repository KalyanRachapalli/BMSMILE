export const usnPattern = /^1(?:BY|TD|TEAI|TE)[0-9]{2}[A-Z]{2}[0-9]{3}$/i
const legacyEmployeePattern = /^[A-Z0-9][A-Z0-9_-]{2,31}$/i
const usnLikePattern = /^[0-9][A-Z]{2,4}[0-9]/i

export function normalizeInstitutionalId(value:string){return value.trim().toUpperCase()}
export function validUsn(value:string){return usnPattern.test(normalizeInstitutionalId(value))}
export function validInstitutionalId(value:string,category:string|null,synthetic=false){
 const normalized=normalizeInstitutionalId(value)
 if(validUsn(normalized))return true
 if(synthetic&&/^SYNTHETIC[0-9]+$/.test(normalized))return true
 if(category==='student'||usnLikePattern.test(normalized))return false
 return (category===null||category==='faculty'||category==='staff')&&legacyEmployeePattern.test(normalized)
}
