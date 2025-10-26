from dataclasses import dataclass

from cdq.dto import Schema


@dataclass
class BusinessPartnerSchema(Schema):
    def typemap_define(self):
        return {
            "business_partner_id": str,
            "name": str,
            "country": str,
            "vat_number": str,
        }

    def project(self):
        return {
            self.fields.business_partner_id.name: {"$toString": "$_id"},
            self.fields.name.name: "$companyName",
            self.fields.country.name: "$address.country",
            self.fields.vat_number.name: {"$ifNull": ["$identifier.vatNumber", ""]},
        }


@dataclass
class CountByCountrySchema(Schema):
    def typemap_define(self):
        return {"country": str, "count": int}

    def project(self):
        return {
            self.fields.country.name: "$country",
            self.fields.count.name: "$count",
        }
